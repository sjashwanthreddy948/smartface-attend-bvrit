"""Geofence, geometry, seminar hall, and RBAC tests for all 6 BVRIT blocks."""

from app.core.config import get_settings
from app.services.geometry import has_self_intersection, polygons_overlap, to_geojson_polygon


def _centroid(coords):
    lat = sum(p[0] for p in coords) / len(coords)
    lng = sum(p[1] for p in coords) / len(coords)
    return lat, lng


def test_all_six_bvrit_buildings_seeded_with_seminar_halls(client):
    resp = client.get("/api/v1/geofences/buildings")
    assert resp.status_code == 200
    buildings = resp.json()
    assert len(buildings) == 6

    by_code = {b["code"]: b for b in buildings}
    assert set(by_code.keys()) == {
        "ELN",
        "VISHWESHWARAYYA",
        "APJ_ABDUL_KALAM",
        "ARYABHATTA",
        "BHASKARA",
        "CIVIL",
    }

    eln_halls = [h["name"] for h in by_code["ELN"]["seminar_halls"]]
    assert eln_halls == ["ELN Seminar Hall 1", "ELN Seminar Hall 2"]

    aryabhatta_halls = [h["name"] for h in by_code["ARYABHATTA"]["seminar_halls"]]
    assert aryabhatta_halls == ["Aryabhatta Seminar Hall 1", "Aryabhatta Seminar Hall 2"]

    # Verify GeoJSON [lng, lat] closed polygon conversion
    eln = by_code["ELN"]
    ring = eln["geojson"]["coordinates"][0]
    assert ring[0] == ring[-1]
    assert ring[0] == [eln["coordinates"][0][1], eln["coordinates"][0][0]]


def test_point_in_polygon_for_all_six_buildings_and_outside(client):
    buildings = client.get("/api/v1/geofences/buildings").json()
    for b in buildings:
        lat, lng = _centroid(b["coordinates"])
        resp = client.post(
            "/api/v1/geofences/test-coordinate",
            json={"lat": lat, "lng": lng, "accuracy_meters": 12.0},
        )
        assert resp.status_code == 200
        result = resp.json()
        assert result["inside_any_building"] is True
        assert b["code"] in result["matched_buildings"]
        assert result["accuracy_acceptable"] is True

    # Outside all buildings (far from campus blocks)
    out_resp = client.post(
        "/api/v1/geofences/test-coordinate",
        json={"lat": 17.7200, "lng": 78.2500, "accuracy_meters": 120.0},
    )
    assert out_resp.status_code == 200
    out_data = out_resp.json()
    assert out_data["inside_any_building"] is False
    assert out_data["status_label"] == "Outside all buildings"
    assert out_data["accuracy_acceptable"] is False
    assert out_data["accuracy_warning"] is not None


def test_geometry_self_intersection_and_overlap_detection():
    bowtie = [
        [17.7240, 78.2530],
        [17.7245, 78.2535],
        [17.7245, 78.2530],
        [17.7240, 78.2535],
    ]
    assert has_self_intersection(bowtie) is True

    square_a = [
        [17.7240, 78.2530],
        [17.7240, 78.2535],
        [17.7245, 78.2535],
        [17.7245, 78.2530],
    ]
    square_b = [
        [17.7242, 78.2532],
        [17.7242, 78.2537],
        [17.7247, 78.2537],
        [17.7247, 78.2532],
    ]
    assert has_self_intersection(square_a) is False
    assert polygons_overlap(square_a, square_b) is True

    geojson = to_geojson_polygon(square_a)
    assert geojson["type"] == "Polygon"
    assert len(geojson["coordinates"][0]) == 5


def test_geofence_mutation_requires_hod_or_admin_and_persists(client):
    client.post("/api/v1/auth/logout")
    buildings = client.get("/api/v1/geofences/buildings").json()
    civil_id = next(b["id"] for b in buildings if b["code"] == "CIVIL")

    unauth = client.patch(
        f"/api/v1/geofences/buildings/{civil_id}",
        json={"validation_status": "Verified"},
    )
    assert unauth.status_code == 401

    settings = get_settings()
    login_resp = client.post(
        "/api/v1/auth/login",
        json={"email": settings.BOOTSTRAP_HOD_EMAIL, "password": settings.BOOTSTRAP_HOD_PASSWORD},
    )
    assert login_resp.status_code == 200

    patch_resp = client.patch(
        f"/api/v1/geofences/buildings/{civil_id}",
        json={"validation_status": "Verified"},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["validation_status"] == "Verified"
