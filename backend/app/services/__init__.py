"""Geofence geometry utilities: point-in-polygon, self-intersection, overlap detection, and GeoJSON conversion."""

from typing import List, Tuple
from app.models.geofence import GeometryCheckOut

Point = Tuple[float, float]


def to_geojson_polygon(coords_lat_lng: List[List[float]]) -> dict:
    """
    Convert Leaflet [lat, lng] coordinates to a closed GeoJSON Polygon ([lng, lat]).
    """
    ring = [[pt[1], pt[0]] for pt in coords_lat_lng]
    if ring and ring[0] != ring[-1]:
        ring.append(ring[0])
    return {"type": "Polygon", "coordinates": [ring]}


def _point_on_segment(px: float, py: float, x1: float, y1: float, x2: float, y2: float, eps: float = 1e-10) -> bool:
    """Return True if point (px, py) lies on segment (x1, y1)-(x2, y2)."""
    cross = (py - y1) * (x2 - x1) - (px - x1) * (y2 - y1)
    if abs(cross) > eps:
        return False
    dot = (px - x1) * (x2 - x1) + (py - y1) * (y2 - y1)
    if dot < -eps:
        return False
    sq_len = (x2 - x1) ** 2 + (y2 - y1) ** 2
    return dot <= sq_len + eps


def point_in_polygon(lat: float, lng: float, polygon_coords: List[List[float]]) -> bool:
    """
    Determine whether (lat, lng) is inside or on the boundary of a polygon
    specified as [[lat, lng], ...] using the ray-casting algorithm.
    """
    n = len(polygon_coords)
    if n < 3:
        return False

    inside = False
    for i in range(n):
        lat1, lng1 = polygon_coords[i]
        lat2, lng2 = polygon_coords[(i + 1) % n]

        if _point_on_segment(lng, lat, lng1, lat1, lng2, lat2):
            return True

        intersects = ((lat1 > lat) != (lat2 > lat)) and (
            lng < (lng2 - lng1) * (lat - lat1) / ((lat2 - lat1) or 1e-15) + lng1
        )
        if intersects:
            inside = not inside

    return inside


def _orientation(p: Point, q: Point, r: Point) -> int:
    val = (q[1] - p[1]) * (r[0] - q[0]) - (q[0] - p[0]) * (r[1] - q[1])
    if abs(val) < 1e-12:
        return 0
    return 1 if val > 0 else 2


def _on_seg(p: Point, q: Point, r: Point) -> bool:
    return (
        min(p[0], r[0]) - 1e-12 <= q[0] <= max(p[0], r[0]) + 1e-12
        and min(p[1], r[1]) - 1e-12 <= q[1] <= max(p[1], r[1]) + 1e-12
    )


def _segments_intersect(p1: Point, q1: Point, p2: Point, q2: Point) -> bool:
    o1 = _orientation(p1, q1, p2)
    o2 = _orientation(p1, q1, q2)
    o3 = _orientation(p2, q2, p1)
    o4 = _orientation(p2, q2, q1)

    if o1 != o2 and o3 != o4:
        return True
    if o1 == 0 and _on_seg(p1, p2, q1):
        return True
    if o2 == 0 and _on_seg(p1, q2, q1):
        return True
    if o3 == 0 and _on_seg(p2, p1, q2):
        return True
    if o4 == 0 and _on_seg(p2, q1, q2):
        return True
    return False


def has_self_intersection(coords: List[List[float]]) -> bool:
    """Return True if any two non-adjacent edges of the polygon intersect."""
    n = len(coords)
    if n < 4:
        return False

    edges = [((coords[i][0], coords[i][1]), (coords[(i + 1) % n][0], coords[(i + 1) % n][1])) for i in range(n)]
    for i in range(n):
        for j in range(i + 1, n):
            # Skip adjacent edges (including wrap-around)
            if abs(i - j) <= 1 or (i == 0 and j == n - 1):
                continue
            if _segments_intersect(edges[i][0], edges[i][1], edges[j][0], edges[j][1]):
                return True
    return False


def polygons_overlap(coords_a: List[List[float]], coords_b: List[List[float]]) -> bool:
    """Return True if two polygons intersect or one is contained inside the other."""
    na, nb = len(coords_a), len(coords_b)
    if na < 3 or nb < 3:
        return False

    for i in range(na):
        a1 = (coords_a[i][0], coords_a[i][1])
        a2 = (coords_a[(i + 1) % na][0], coords_a[(i + 1) % na][1])
        for j in range(nb):
            b1 = (coords_b[j][0], coords_b[j][1])
            b2 = (coords_b[(j + 1) % nb][0], coords_b[(j + 1) % nb][1])
            if _segments_intersect(a1, a2, b1, b2):
                return True

    if any(point_in_polygon(pt[0], pt[1], coords_b) for pt in coords_a):
        return True
    if any(point_in_polygon(pt[0], pt[1], coords_a) for pt in coords_b):
        return True

    return False


def evaluate_building_geometry(
    building_code: str,
    coords: List[List[float]],
    other_buildings: List[dict],
) -> GeometryCheckOut:
    """Validate polygon geometry and detect overlaps against other campus buildings."""
    warnings: List[str] = []
    self_int = has_self_intersection(coords)
    if self_int:
        warnings.append("Polygon edges self-intersect; adjust boundary vertices.")

    overlapping: List[str] = []
    for other in other_buildings:
        if other.get("code") == building_code:
            continue
        other_coords = other.get("coordinates") or []
        if polygons_overlap(coords, other_coords):
            overlapping.append(other["code"])

    if overlapping:
        warnings.append(f"Polygon overlaps with: {', '.join(overlapping)}.")

    is_valid = len(coords) >= 3 and not self_int
    return GeometryCheckOut(
        is_valid=is_valid,
        has_self_intersection=self_int,
        overlapping_building_codes=overlapping,
        warnings=warnings,
    )
