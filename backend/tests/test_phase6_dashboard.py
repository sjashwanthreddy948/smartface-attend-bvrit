"""Tests for Phase 6-7 HOD Dashboard, Live WebSocket, Missing Students, Review Centre, Analytics, Reports & RBAC."""

from datetime import datetime, timedelta, timezone
import pytest
from starlette.websockets import WebSocketDisconnect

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


def test_hod_dashboard_intelligence_missing_review_analytics_and_exports(client, monkeypatch):
    _login_hod(client)

    # 1. Register two AIML Year 2 Section A students
    for roll, name in [("24211A6661", "Student SixtyOne"), ("24211A6662", "Student SixtyTwo")]:
        res = client.post(
            "/api/v1/students",
            json={
                "roll_number": roll,
                "full_name": name,
                "branch": "AIML",
                "academic_year": "2",
                "section": "A",
            },
        )
        assert res.status_code == 201

    buildings = client.get("/api/v1/geofences/buildings").json()
    eln = next(b for b in buildings if b["code"] == "ELN")
    eln_lat = sum(p[0] for p in eln["coordinates"]) / len(eln["coordinates"])
    eln_lng = sum(p[1] for p in eln["coordinates"]) / len(eln["coordinates"])

    now = datetime.now(timezone.utc)
    sess = client.post(
        "/api/v1/sessions",
        json={
            "title": "Phase 6 Intelligence Session",
            "branch": "AIML",
            "academic_year": "2",
            "sections": ["A"],
            "building_id": eln["id"],
            "start_time": (now - timedelta(minutes=5)).isoformat(),
            "end_time": (now + timedelta(minutes=60)).isoformat(),
            "auto_activate": True,
        },
    ).json()
    session_id = sess["id"]

    # 2. Student 61 marks attendance inside ELN with good GPS
    _login_student(client, monkeypatch, "24211A6661")
    ok_att = client.post(
        f"/api/v1/student/sessions/{session_id}/mark-attendance",
        json={"lat": eln_lat, "lng": eln_lng, "accuracy_meters": 10.0},
    )
    assert ok_att.status_code == 200
    assert ok_att.json()["status"] == "Present"

    # Student 62 attempts outside ELN -> Failed + Suspicious event created
    _login_student(client, monkeypatch, "24211A6662")
    bad_att = client.post(
        f"/api/v1/student/sessions/{session_id}/mark-attendance",
        json={"lat": 17.730, "lng": 78.260, "accuracy_meters": 12.0},
    )
    assert bad_att.status_code == 200
    assert bad_att.json()["status"] == "Failed"

    # Student 62 submits a correction request
    corr = client.post(
        "/api/v1/student/correction-requests",
        json={"session_code": sess["session_code"], "reason": "GPS drifted while seated in ELN block."},
    )
    assert corr.status_code == 201
    corr_id = corr.json()["id"]

    # RBAC check: student cannot access HOD dashboard endpoints or WebSocket
    assert client.get("/api/v1/dashboard/summary").status_code == 403
    assert client.get("/api/v1/dashboard/missing-students").status_code == 403
    assert client.get("/api/v1/dashboard/suspicious-events").status_code == 403
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect("/api/v1/ws/live-attendance"):
            pass

    # 3. Switch back to HOD
    _login_hod(client)

    # Summary check while session is active
    summary = client.get(f"/api/v1/dashboard/summary?session_id={session_id}").json()
    assert summary["total_eligible_students"] == 2
    assert summary["present_students"] == 1
    assert summary["failed_attempts"] == 1
    assert summary["flagged_attempts"] >= 1
    assert summary["active_sessions"] >= 1

    # Live snapshot check
    live = client.get("/api/v1/dashboard/live").json()
    assert live["counts"]["accepted"] >= 1
    assert len(live["recent_events"]) >= 2

    # WebSocket connection succeeds for HOD
    with client.websocket_connect("/api/v1/ws/live-attendance") as ws:
        msg = ws.receive_json()
        assert msg["type"] == "connected"

    # Missing students check (Student 62 is Failed, not Present)
    missing = client.get(f"/api/v1/dashboard/missing-students?session_id={session_id}").json()
    assert missing["summary"]["total_missing_or_pending"] == 1
    assert missing["rows"][0]["roll_number"] == "24211A6662"

    # Close session and verify summary & missing still classify accurately
    client.post(f"/api/v1/sessions/{session_id}/close")

    # 4. Suspicious events & HOD Review Centre decision
    events = client.get(f"/api/v1/dashboard/suspicious-events?session_id={session_id}").json()
    assert len(events) == 1
    ev_id = events[0]["id"]
    assert events[0]["roll_number"] == "24211A6662"

    rev = client.post(
        f"/api/v1/dashboard/suspicious-events/{ev_id}/review",
        json={
            "new_status": "Cleared",
            "action_type": "clear_false_positive",
            "reason": "Verified student in ELN seminar hall",
            "comments": "GPS multipath near concrete wall",
        },
    )
    assert rev.status_code == 200
    assert rev.json()["new_status"] == "Cleared"

    hist = client.get(f"/api/v1/dashboard/suspicious-events/{ev_id}/history").json()
    assert len(hist) == 1
    assert hist[0]["new_status"] == "Cleared"

    # 5. Correction request review
    corr_list = client.get("/api/v1/dashboard/correction-requests").json()
    assert any(c["id"] == corr_id for c in corr_list)
    corr_rev = client.post(
        f"/api/v1/dashboard/correction-requests/{corr_id}/review",
        json={"decision": "Approved", "comments": "Confirmed with faculty"},
    )
    assert corr_rev.status_code == 200
    assert corr_rev.json()["status"] == "Approved"

    # 6. Analytics & CSV/Excel report exports
    analytics = client.get(f"/api/v1/dashboard/analytics?session_id={session_id}").json()
    assert analytics["total_records"] == 2
    assert len(analytics["by_building"]) == 1

    csv_resp = client.get(f"/api/v1/dashboard/reports/export?report_type=session&format=csv&session_id={session_id}")
    assert csv_resp.status_code == 200
    assert "text/csv" in csv_resp.headers["content-type"]
    assert "Phase 6 Intelligence Session" in csv_resp.text

    xlsx_resp = client.get(f"/api/v1/dashboard/reports/export?report_type=missing&format=xlsx&session_id={session_id}")
    assert xlsx_resp.status_code == 200
    assert "spreadsheetml" in xlsx_resp.headers["content-type"]

    # 7. Audit logs & settings
    logs = client.get("/api/v1/dashboard/audit-logs?action=SUSPICIOUS_EVENT_REVIEWED").json()
    assert len(logs) >= 1
    settings_resp = client.get("/api/v1/dashboard/settings")
    assert settings_resp.status_code == 200
    assert settings_resp.json()["display_timezone"] == "Asia/Kolkata"

