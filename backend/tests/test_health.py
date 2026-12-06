"""Health endpoint tests."""


def test_health_endpoint(client):
    resp = client.get("/api/v1/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert data["display_timezone"] == "Asia/Kolkata"
    assert data["counts"]["buildings"] == 6
    assert data["counts"]["students"] == 0
