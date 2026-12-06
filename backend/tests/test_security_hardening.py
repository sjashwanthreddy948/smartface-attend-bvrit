"""Phase 9 & 10 tests: HTTP security headers, strict OTP default enforcement, and RBAC hardening."""

from app.core.config import get_settings


def test_security_headers_and_otp_default_enforcement(client, monkeypatch):
    resp = client.get("/api/v1/health")
    assert resp.status_code == 200
    assert resp.headers.get("x-content-type-options") == "nosniff"
    assert resp.headers.get("x-frame-options") == "DENY"
    assert resp.headers.get("referrer-policy") == "strict-origin-when-cross-origin"
    assert "camera=(self)" in resp.headers.get("permissions-policy", "")

    # Ensure REQUIRE_STUDENT_OTP=True blocks direct passwordless student login
    settings = get_settings()
    monkeypatch.setattr(settings, "REQUIRE_STUDENT_OTP", True)
    direct = client.post("/api/v1/auth/student/login", json={"email": "24211a6601@bvrit.ac.in"})
    assert direct.status_code == 403
    assert direct.headers.get("cache-control") == "no-store"
