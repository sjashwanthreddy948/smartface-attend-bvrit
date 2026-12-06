"""Authentication and strict @bvrit.ac.in email validation tests."""

from app.core.config import get_settings


def test_student_email_rejects_non_bvrit_domains(client):
    for bad_email in [
        "24211A6601@gmail.com",
        "24211A6601@yahoo.com",
        "24211A6601@bvrit.edu.in",
        "not-an-email",
    ]:
        resp = client.post("/api/v1/auth/student/validate-email", json={"email": bad_email})
        assert resp.status_code == 200
        data = resp.json()
        assert data["valid_format"] is False
        assert data["domain_allowed"] is False


def test_student_email_accepts_bvrit_format_but_reports_unregistered(client):
    resp = client.post("/api/v1/auth/student/validate-email", json={"email": "24211A6601@bvrit.ac.in"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["valid_format"] is True
    assert data["domain_allowed"] is True
    assert data["roll_number"] == "24211A6601"
    assert data["registered"] is False


def test_hod_login_and_me(client):
    settings = get_settings()
    resp = client.post(
        "/api/v1/auth/login",
        json={
            "email": settings.BOOTSTRAP_HOD_EMAIL,
            "password": settings.BOOTSTRAP_HOD_PASSWORD,
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["user"]["role"] == "hod"
    assert data["access_token"]

    me_resp = client.get("/api/v1/auth/me")
    assert me_resp.status_code == 200
    assert me_resp.json()["email"] == settings.BOOTSTRAP_HOD_EMAIL


def test_student_otp_flow_and_rbac_isolation(client, monkeypatch):
    from app.core.rate_limit import login_attempt_limiter, otp_request_limiter

    otp_request_limiter.reset()
    login_attempt_limiter.reset()
    settings = get_settings()

    # 1. Login as HOD and register a test student
    client.post(
        "/api/v1/auth/login",
        json={"email": settings.BOOTSTRAP_HOD_EMAIL, "password": settings.BOOTSTRAP_HOD_PASSWORD},
    )
    client.post(
        "/api/v1/students",
        json={
            "roll_number": "24211A6699",
            "full_name": "Phase Four Student",
            "branch": "AIML",
            "academic_year": "2",
            "section": "A",
        },
    )
    client.post("/api/v1/auth/logout")

    # 2. Unregistered student is rejected
    unreg = client.post(
        "/api/v1/auth/student/request-otp",
        json={"email": "24211A0000@bvrit.ac.in"},
    )
    assert unreg.status_code == 403

    # 3. Unconfigured email provider refuses to simulate delivery
    monkeypatch.setattr(settings, "EMAIL_PROVIDER", "unconfigured")
    unconf = client.post(
        "/api/v1/auth/student/request-otp",
        json={"email": "24211A6699@bvrit.ac.in"},
    )
    assert unconf.status_code == 503

    # 4. In dev_console mode, OTP can be requested & verified
    monkeypatch.setattr(settings, "EMAIL_PROVIDER", "dev_console")
    otp_req = client.post(
        "/api/v1/auth/student/request-otp",
        json={"email": "24211A6699@bvrit.ac.in"},
    )
    assert otp_req.status_code == 200
    otp_code = otp_req.json()["dev_otp_preview"]
    assert len(otp_code) == 6

    verify = client.post(
        "/api/v1/auth/student/verify-otp",
        json={"email": "24211A6699@bvrit.ac.in", "otp": otp_code},
    )
    assert verify.status_code == 200
    assert verify.json()["user"]["role"] == "student"

    # 5. Student can access own profile & correction requests, but NOT HOD endpoints
    prof = client.get("/api/v1/student/profile")
    assert prof.status_code == 200
    assert prof.json()["roll_number"] == "24211A6699"

    corr = client.post(
        "/api/v1/student/correction-requests",
        json={"session_code": "CRT-01", "reason": "GPS signal was weak inside ELN Seminar Hall 1."},
    )
    assert corr.status_code == 201

    hod_only = client.get("/api/v1/students")
    assert hod_only.status_code == 403
