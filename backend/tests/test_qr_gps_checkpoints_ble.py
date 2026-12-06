"""Phase D-I tests: Signed QR challenges, fresh GPS, random checkpoints, biometrics, BLE beacons & dashboard."""

from datetime import datetime, timedelta, timezone
import json
import time

from app.core.config import get_settings
from app.core.rate_limit import login_attempt_limiter, otp_request_limiter
from app.services.biometric_adapter import evaluate_biometric_verification


def _login_hod(client):
    settings = get_settings()
    resp = client.post(
        "/api/v1/auth/login",
        json={"email": settings.BOOTSTRAP_HOD_EMAIL, "password": settings.BOOTSTRAP_HOD_PASSWORD},
    )
    assert resp.status_code == 200


def _login_student(client, monkeypatch, roll_number: str):
    otp_request_limiter.reset()
    login_attempt_limiter.reset()
    settings = get_settings()
    monkeypatch.setattr(settings, "EMAIL_PROVIDER", "dev_console")
    email = f"{roll_number.lower()}@bvrit.ac.in"
    r1 = client.post("/api/v1/auth/student/request-otp", json={"email": email})
    assert r1.status_code == 200
    otp = r1.json()["dev_otp_preview"]
    r2 = client.post("/api/v1/auth/student/verify-otp", json={"email": email, "otp": otp})
    assert r2.status_code == 200


def test_biometric_adapter_states(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "FACE_VERIFICATION_PROVIDER", "unconfigured")

    # 1. Missing enrollment
    r1 = evaluate_biometric_verification(
        face_enrollment_status="Pending",
        has_enrolled_photo=False,
        biometric_consent_given=True,
        require_biometric=True,
    )
    assert r1.status == "enrollment_pending"
    assert "Face enrollment pending" in r1.message

    # 2. Consent required
    r2 = evaluate_biometric_verification(
        face_enrollment_status="Enrolled",
        has_enrolled_photo=True,
        biometric_consent_given=False,
        require_biometric=True,
    )
    assert r2.status == "consent_required"

    # 3. Unconfigured provider
    r3 = evaluate_biometric_verification(
        face_enrollment_status="Enrolled",
        has_enrolled_photo=True,
        biometric_consent_given=True,
        require_biometric=True,
        live_photo_captured=True,
        blink_detected=True,
    )
    assert r3.status == "service_unconfigured"
    assert r3.message == "Face verification service is not configured."


def test_qr_gps_checkpoints_and_ble_workflow(client, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "MAX_ACCEPTABLE_GPS_ACCURACY_METERS", 75.0)
    _login_hod(client)

    client.post(
        "/api/v1/students",
        json={
            "roll_number": "24211A6691",
            "full_name": "QR Workflow Student",
            "branch": "AIML",
            "academic_year": "3",
            "section": "B",
        },
    )

    buildings = client.get("/api/v1/geofences/buildings").json()
    eln = next(b for b in buildings if b["code"] == "ELN")
    eln_lat = sum(p[0] for p in eln["coordinates"]) / len(eln["coordinates"])
    eln_lng = sum(p[1] for p in eln["coordinates"]) / len(eln["coordinates"])
    hall_id = eln["seminar_halls"][0]["id"]

    # Register BLE beacon (disabled until physical hardware installed)
    ble = client.post(
        "/api/v1/geofences/ble-beacons",
        json={
            "beacon_id": "BVRIT-ELN-SH1-01",
            "building_id": eln["id"],
            "seminar_hall_id": hall_id,
            "enabled": False,
            "hardware_metadata": {"vendor": "iBeacon", "tx_power": -59},
        },
    )
    assert ble.status_code == 201
    beacons = client.get(f"/api/v1/geofences/ble-beacons?building_id={eln['id']}").json()
    assert len(beacons) == 1
    assert beacons[0]["enabled"] is False

    now = datetime.now(timezone.utc)
    sess = client.post(
        "/api/v1/sessions",
        json={
            "title": "QR + Blink Session",
            "branch": "AIML",
            "academic_year": "3",
            "sections": ["B"],
            "building_id": eln["id"],
            "seminar_hall_id": hall_id,
            "start_time": (now - timedelta(minutes=5)).isoformat(),
            "end_time": (now + timedelta(minutes=60)).isoformat(),
            "require_biometric": False,
            "auto_activate": True,
        },
    ).json()
    session_id = sess["id"]

    # Generate initial QR challenge (10s) and an already-expired-ready 5s challenge
    qr_init = client.post(
        f"/api/v1/sessions/{session_id}/qr-challenge",
        json={"checkpoint_type": "initial", "expiry_seconds": 15},
    ).json()
    qr_token = qr_init["qr_token"]

    # Student scans QR
    _login_student(client, monkeypatch, "24211A6691")

    # 1. Invalid signature rejected
    tampered = json.loads(qr_token)
    tampered["s"] = "0" * 64
    r_bad_sig = client.post(
        "/api/v1/student/qr/validate-and-mark",
        json={"qr_token": json.dumps(tampered), "lat": eln_lat, "lng": eln_lng, "accuracy_meters": 10.0},
    )
    assert r_bad_sig.status_code == 401

    # 2. Stale location rejected cleanly as Technical failure
    r_stale = client.post(
        "/api/v1/student/qr/validate-and-mark",
        json={
            "qr_token": qr_token,
            "lat": eln_lat,
            "lng": eln_lng,
            "accuracy_meters": 10.0,
            "device_location_timestamp": (now - timedelta(minutes=3)).isoformat(),
        },
    )
    assert r_stale.status_code == 200
    assert r_stale.json()["decision"] == "Technical failure"

    # 3. Poor GPS accuracy -> retry prompt (Technical failure)
    r_poor = client.post(
        "/api/v1/student/qr/validate-and-mark",
        json={"qr_token": qr_token, "lat": eln_lat, "lng": eln_lng, "accuracy_meters": 150.0},
    )
    assert r_poor.status_code == 200
    assert r_poor.json()["decision"] == "Technical failure"

    # 4. Outside building -> Rejected
    r_out = client.post(
        "/api/v1/student/qr/validate-and-mark",
        json={"qr_token": qr_token, "lat": 17.730, "lng": 78.260, "accuracy_meters": 10.0},
    )
    assert r_out.status_code == 200
    assert r_out.json()["decision"] == "Rejected"

    # 5. Attempting QR scan WITHOUT prior Face+Location verification is blocked (403)
    r_no_ticket = client.post(
        "/api/v1/student/qr/validate-and-mark",
        json={"qr_token": qr_token, "lat": eln_lat, "lng": eln_lng, "accuracy_meters": 12.0},
    )
    assert r_no_ticket.status_code == 403

    # 6. Step 1: Face+Location outside building -> Rejected (not unlocked)
    r_face_out = client.post(
        f"/api/v1/student/sessions/{session_id}/verify-face-and-unlock-qr",
        json={"lat": 17.730, "lng": 78.260, "accuracy_meters": 12.0},
    )
    assert r_face_out.status_code == 200
    assert r_face_out.json()["unlocked"] is False
    assert r_face_out.json()["decision"] == "Rejected"

    # 7. Step 1: Preflight inside ELN -> authorizes blink-to-capture camera
    r_face_pre = client.post(
        f"/api/v1/student/sessions/{session_id}/verify-face-and-unlock-qr",
        json={"lat": eln_lat, "lng": eln_lng, "accuracy_meters": 12.0},
    )
    assert r_face_pre.status_code == 200
    assert r_face_pre.json()["gps_verified"] is True
    assert r_face_pre.json()["requires_blink_camera"] is True

    # 8. Step 1: Blink captured inside ELN -> unlocks 5-minute QR window
    r_face_ok = client.post(
        f"/api/v1/student/sessions/{session_id}/verify-face-and-unlock-qr",
        json={
            "lat": eln_lat,
            "lng": eln_lng,
            "accuracy_meters": 12.0,
            "biometric_consent_given": True,
            "live_photo_captured": True,
            "blink_detected": True,
        },
    )
    assert r_face_ok.status_code == 200
    assert r_face_ok.json()["unlocked"] is True
    assert r_face_ok.json()["expires_in_seconds"] == 300
    ticket_id = r_face_ok.json()["verification_ticket_id"]

    # 9. Step 2: Scan QR within 5 minutes -> Accepted
    r_sub = client.post(
        "/api/v1/student/qr/validate-and-mark",
        json={
            "qr_token": qr_token,
            "verification_ticket_id": ticket_id,
            "lat": eln_lat,
            "lng": eln_lng,
            "accuracy_meters": 12.0,
            "stage": "submit",
            "biometric_consent_given": True,
            "live_photo_captured": True,
            "blink_detected": True,
        },
    )
    assert r_sub.status_code == 200
    assert r_sub.json()["decision"] == "Accepted"
    assert r_sub.json()["checkpoint_count"] == 1

    # 10. Reusing the same QR challenge is blocked
    r_reuse = client.post(
        "/api/v1/student/qr/validate-and-mark",
        json={
            "qr_token": qr_token,
            "verification_ticket_id": ticket_id,
            "lat": eln_lat,
            "lng": eln_lng,
            "accuracy_meters": 12.0,
        },
    )
    assert r_reuse.status_code == 409

    # 8. HOD triggers a Random Checkpoint QR -> Student scans -> checkpoint_count = 2
    _login_hod(client)
    qr_chk = client.post(
        f"/api/v1/sessions/{session_id}/qr-challenge",
        json={"checkpoint_type": "checkpoint", "expiry_seconds": 15},
    ).json()

    _login_student(client, monkeypatch, "24211A6691")
    r_chk = client.post(
        "/api/v1/student/qr/validate-and-mark",
        json={"qr_token": qr_chk["qr_token"], "lat": eln_lat, "lng": eln_lng, "accuracy_meters": 10.0},
    )
    assert r_chk.status_code == 200
    assert r_chk.json()["decision"] == "Accepted"
    assert r_chk.json()["checkpoint_count"] == 2

    # 9. HOD dashboard reflects real checkpoint & GPS failure counts
    _login_hod(client)
    summary = client.get(f"/api/v1/dashboard/summary?session_id={session_id}").json()
    assert summary["successful_checkpoints"] >= 2
    assert summary["failed_gps_checks"] >= 1

