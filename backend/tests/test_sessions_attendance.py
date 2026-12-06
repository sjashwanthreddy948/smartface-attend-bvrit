"""Tests for Phase 5 CRT sessions, geofenced attendance engine, duplicate prevention, and anomaly flags."""

from datetime import datetime, timedelta, timezone
from app.core.config import get_settings
from app.core.rate_limit import login_attempt_limiter, otp_request_limiter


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


def test_crt_session_and_geofenced_attendance_flow(client, monkeypatch):
    _login_hod(client)

    # Register two AIML Year 2 Section A students
    for roll, name in [("24211A6651", "Student FiftyOne"), ("24211A6652", "Student FiftyTwo")]:
        client.post(
            "/api/v1/students",
            json={
                "roll_number": roll,
                "full_name": name,
                "branch": "AIML",
                "academic_year": "2",
                "section": "A",
            },
        )

    buildings = client.get("/api/v1/geofences/buildings").json()
    eln = next(b for b in buildings if b["code"] == "ELN")
    eln_lat = sum(p[0] for p in eln["coordinates"]) / len(eln["coordinates"])
    eln_lng = sum(p[1] for p in eln["coordinates"]) / len(eln["coordinates"])

    now = datetime.now(timezone.utc)
    sess_resp = client.post(
        "/api/v1/sessions",
        json={
            "title": "AIML CRT Session 1",
            "branch": "AIML",
            "academic_year": "2",
            "sections": ["A"],
            "building_id": eln["id"],
            "start_time": (now - timedelta(minutes=5)).isoformat(),
            "end_time": (now + timedelta(minutes=55)).isoformat(),
            "auto_activate": True,
        },
    )
    assert sess_resp.status_code == 201
    session_id = sess_resp.json()["id"]

    # Student 1 logs in
    _login_student(client, monkeypatch, "24211A6651")
    active = client.get("/api/v1/student/sessions/active").json()
    assert any(s["id"] == session_id for s in active)

    # Outside ELN -> Failed
    outside_res = client.post(
        f"/api/v1/student/sessions/{session_id}/mark-attendance",
        json={"lat": 17.7200, "lng": 78.2500, "accuracy_meters": 10.0, "device_fingerprint": "dev-abc"},
    )
    assert outside_res.status_code == 200
    assert outside_res.json()["status"] == "Failed"
    assert outside_res.json()["inside_geofence"] is False

    # Inside ELN -> Present
    inside_res = client.post(
        f"/api/v1/student/sessions/{session_id}/mark-attendance",
        json={"lat": eln_lat, "lng": eln_lng, "accuracy_meters": 12.0, "device_fingerprint": "dev-abc"},
    )
    assert inside_res.status_code == 200
    assert inside_res.json()["status"] == "Present"

    # Duplicate attempt -> 409
    dup_res = client.post(
        f"/api/v1/student/sessions/{session_id}/mark-attendance",
        json={"lat": eln_lat, "lng": eln_lng, "accuracy_meters": 12.0, "device_fingerprint": "dev-abc"},
    )
    assert dup_res.status_code == 409

    # Student 2 reuses same device fingerprint inside ELN -> Pending manual review
    _login_student(client, monkeypatch, "24211A6652")
    reuse_res = client.post(
        f"/api/v1/student/sessions/{session_id}/mark-attendance",
        json={"lat": eln_lat, "lng": eln_lng, "accuracy_meters": 12.0, "device_fingerprint": "dev-abc"},
    )
    assert reuse_res.status_code == 200
    assert reuse_res.json()["status"] == "Pending"
    assert reuse_res.json()["risk_score"] >= 40

    # HOD closes & reopens session with audited reason
    _login_hod(client)
    closed = client.post(f"/api/v1/sessions/{session_id}/close")
    assert closed.status_code == 200
    assert closed.json()["status"] == "Closed"

    reopened = client.post(
        f"/api/v1/sessions/{session_id}/reopen",
        json={"reason": "Extended CRT session by 15 minutes for late batch."},
    )
    assert reopened.status_code == 200
    assert reopened.json()["status"] == "Active"
