"""BVRIT Campus Geofence, Building Polygon, and Seminar Hall API endpoints."""

from datetime import datetime, timezone
from typing import List
from bson import ObjectId
from fastapi import APIRouter, Depends, Query
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.api.deps import get_db, require_roles
from app.core.config import get_settings
from app.core.exceptions import AppError
from app.models.geofence import (
    BuildingCreate,
    BuildingOut,
    BuildingUpdate,
    CoordinateTestRequest,
    CoordinateTestResult,
    GeofenceImportPayload,
    SeminarHallCreate,
    SeminarHallOut,
    ValidationStatus,
)
from app.models.user import UserRole
from app.services.audit_service import record_audit_log
from app.services.geometry import (
    evaluate_building_geometry,
    point_in_polygon,
    to_geojson_polygon,
)

router = APIRouter(prefix="/geofences", tags=["geofences"])


def _serialize_hall(doc: dict) -> SeminarHallOut:
    return SeminarHallOut(
        id=str(doc["_id"]),
        building_id=doc["building_id"],
        name=doc["name"],
        floor=doc.get("floor"),
        capacity=doc.get("capacity"),
        polygon=doc.get("polygon", []),
        beacon_uuids=doc.get("beacon_uuids", []),
        wifi_bssids=doc.get("wifi_bssids", []),
        indoor_hardware_configured=doc.get("indoor_hardware_configured", False),
        notes=doc.get("notes"),
        created_at=doc["created_at"],
        updated_at=doc["updated_at"],
    )


async def _serialize_building(
    doc: dict,
    all_buildings: List[dict],
    db: AsyncIOMotorDatabase,
) -> BuildingOut:
    bid = str(doc["_id"])
    halls_cursor = db["seminar_halls"].find({"building_id": bid}).sort("name", 1)
    halls = [_serialize_hall(h) async for h in halls_cursor]

    geom_check = evaluate_building_geometry(
        building_code=doc["code"],
        coords=doc["coordinates"],
        other_buildings=all_buildings,
    )

    return BuildingOut(
        id=bid,
        code=doc["code"],
        name=doc["name"],
        color=doc["color"],
        enabled=doc.get("enabled", True),
        validation_status=ValidationStatus(doc.get("validation_status", ValidationStatus.NEEDS_VALIDATION.value)),
        coordinates=doc["coordinates"],
        notes=doc.get("notes"),
        geojson=to_geojson_polygon(doc["coordinates"]),
        geometry_check=geom_check,
        seminar_halls=halls,
        created_at=doc["created_at"],
        updated_at=doc["updated_at"],
    )


@router.get("/buildings", response_model=List[BuildingOut])
async def list_buildings(db: AsyncIOMotorDatabase = Depends(get_db)) -> List[BuildingOut]:
    """List all BVRIT campus buildings with GeoJSON, geometry validation, and seminar halls."""
    all_docs = await db["buildings"].find({}).sort("name", 1).to_list(length=200)
    return [await _serialize_building(doc, all_docs, db) for doc in all_docs]


@router.post("/buildings", response_model=BuildingOut, status_code=201)
async def create_building(
    payload: BuildingCreate,
    db: AsyncIOMotorDatabase = Depends(get_db),
    current_user: dict = Depends(require_roles(UserRole.HOD, UserRole.ADMIN)),
) -> BuildingOut:
    """Create a new campus building geofence (HOD/Admin only)."""
    code = payload.code.strip().upper().replace(" ", "_")
    existing = await db["buildings"].find_one({"code": code})
    if existing:
        raise AppError(409, "BUILDING_EXISTS", f"Building with code '{code}' already exists.")

    now = datetime.now(timezone.utc)
    doc = {
        "code": code,
        "name": payload.name.strip(),
        "color": payload.color,
        "enabled": payload.enabled,
        "validation_status": payload.validation_status.value,
        "coordinates": payload.coordinates,
        "notes": payload.notes,
        "created_at": now,
        "updated_at": now,
    }
    res = await db["buildings"].insert_one(doc)
    doc["_id"] = res.inserted_id

    await record_audit_log(
        db,
        action="GEOFENCE_BUILDING_CREATED",
        resource_type="building",
        resource_id=str(res.inserted_id),
        actor=current_user,
        details={"code": code, "name": doc["name"]},
    )

    all_docs = await db["buildings"].find({}).to_list(length=200)
    return await _serialize_building(doc, all_docs, db)


@router.patch("/buildings/{building_id}", response_model=BuildingOut)
async def update_building(
    building_id: str,
    payload: BuildingUpdate,
    db: AsyncIOMotorDatabase = Depends(get_db),
    current_user: dict = Depends(require_roles(UserRole.HOD, UserRole.ADMIN)),
) -> BuildingOut:
    """Update a building's polygon vertices, color, validation status, or enabled state (HOD/Admin only)."""
    try:
        oid = ObjectId(building_id)
    except Exception:
        raise AppError(400, "INVALID_ID", "Invalid building ID.")

    existing = await db["buildings"].find_one({"_id": oid})
    if not existing:
        raise AppError(404, "BUILDING_NOT_FOUND", "Building not found.")

    updates = payload.model_dump(exclude_none=True)
    if "validation_status" in updates and isinstance(updates["validation_status"], ValidationStatus):
        updates["validation_status"] = updates["validation_status"].value

    if "coordinates" in updates and len(updates["coordinates"]) < 3:
        raise AppError(422, "INVALID_POLYGON", "A building polygon must have at least 3 vertices.")

    updates["updated_at"] = datetime.now(timezone.utc)
    await db["buildings"].update_one({"_id": oid}, {"$set": updates})
    updated = await db["buildings"].find_one({"_id": oid})

    await record_audit_log(
        db,
        action="GEOFENCE_BUILDING_UPDATED",
        resource_type="building",
        resource_id=building_id,
        actor=current_user,
        details={
            "code": existing["code"],
            "updated_fields": [k for k in updates.keys() if k != "updated_at"],
        },
    )

    all_docs = await db["buildings"].find({}).to_list(length=200)
    return await _serialize_building(updated, all_docs, db)


@router.post("/buildings/{building_id}/seminar-halls", response_model=SeminarHallOut, status_code=201)
async def create_seminar_hall(
    building_id: str,
    payload: SeminarHallCreate,
    db: AsyncIOMotorDatabase = Depends(get_db),
    current_user: dict = Depends(require_roles(UserRole.HOD, UserRole.ADMIN)),
) -> SeminarHallOut:
    """Add an indoor seminar hall sub-zone to a building (HOD/Admin only)."""
    try:
        oid = ObjectId(building_id)
    except Exception:
        raise AppError(400, "INVALID_ID", "Invalid building ID.")

    building = await db["buildings"].find_one({"_id": oid})
    if not building:
        raise AppError(404, "BUILDING_NOT_FOUND", "Building not found.")

    hall_name = payload.name.strip()
    dup = await db["seminar_halls"].find_one({"building_id": building_id, "name": hall_name})
    if dup:
        raise AppError(409, "SEMINAR_HALL_EXISTS", f"'{hall_name}' already exists in this building.")

    now = datetime.now(timezone.utc)
    doc = {
        "building_id": building_id,
        "name": hall_name,
        "floor": payload.floor,
        "capacity": payload.capacity,
        "polygon": [p.model_dump() for p in payload.polygon],
        "beacon_uuids": payload.beacon_uuids,
        "wifi_bssids": payload.wifi_bssids,
        "indoor_hardware_configured": payload.indoor_hardware_configured,
        "notes": payload.notes,
        "created_at": now,
        "updated_at": now,
    }
    res = await db["seminar_halls"].insert_one(doc)
    doc["_id"] = res.inserted_id

    await record_audit_log(
        db,
        action="SEMINAR_HALL_CREATED",
        resource_type="seminar_hall",
        resource_id=str(res.inserted_id),
        actor=current_user,
        details={"building_code": building["code"], "name": hall_name},
    )
    return _serialize_hall(doc)


@router.delete("/seminar-halls/{hall_id}")
async def delete_seminar_hall(
    hall_id: str,
    db: AsyncIOMotorDatabase = Depends(get_db),
    current_user: dict = Depends(require_roles(UserRole.HOD, UserRole.ADMIN)),
) -> dict:
    """Delete an indoor seminar hall sub-zone (HOD/Admin only)."""
    try:
        oid = ObjectId(hall_id)
    except Exception:
        raise AppError(400, "INVALID_ID", "Invalid seminar hall ID.")

    hall = await db["seminar_halls"].find_one({"_id": oid})
    if not hall:
        raise AppError(404, "SEMINAR_HALL_NOT_FOUND", "Seminar hall not found.")

    await db["seminar_halls"].delete_one({"_id": oid})
    await record_audit_log(
        db,
        action="SEMINAR_HALL_DELETED",
        resource_type="seminar_hall",
        resource_id=hall_id,
        actor=current_user,
        details={"name": hall["name"]},
    )
    return {"deleted": True, "id": hall_id}


@router.post("/test-coordinate", response_model=CoordinateTestResult)
async def test_coordinate(
    payload: CoordinateTestRequest,
    only_enabled: bool = Query(default=True),
    db: AsyncIOMotorDatabase = Depends(get_db),
) -> CoordinateTestResult:
    """
    Test a [lat, lng] coordinate (and optional GPS accuracy) against BVRIT campus building polygons.
    """
    settings = get_settings()
    query = {"enabled": True} if only_enabled else {}
    buildings = await db["buildings"].find(query).to_list(length=200)

    matched_codes: List[str] = []
    matched_names: List[str] = []
    for b in buildings:
        if point_in_polygon(payload.lat, payload.lng, b["coordinates"]):
            matched_codes.append(b["code"])
            matched_names.append(b["name"])

    accuracy_acceptable = True
    accuracy_warning = None
    if payload.accuracy_meters is not None:
        if payload.accuracy_meters > settings.MAX_ACCEPTABLE_GPS_ACCURACY_METERS:
            accuracy_acceptable = False
            accuracy_warning = (
                f"GPS accuracy ({payload.accuracy_meters:.1f}m) exceeds maximum threshold "
                f"({settings.MAX_ACCEPTABLE_GPS_ACCURACY_METERS:.0f}m). Requires retry or manual review."
            )
        elif payload.accuracy_meters > settings.DEFAULT_GPS_ACCURACY_THRESHOLD_METERS:
            accuracy_warning = (
                f"GPS accuracy ({payload.accuracy_meters:.1f}m) is moderate "
                f"(recommended <= {settings.DEFAULT_GPS_ACCURACY_THRESHOLD_METERS:.0f}m)."
            )

    inside_any = len(matched_codes) > 0
    if inside_any:
        status_label = f"Inside: {', '.join(matched_names)}"
    else:
        status_label = "Outside all buildings"

    return CoordinateTestResult(
        lat=payload.lat,
        lng=payload.lng,
        accuracy_meters=payload.accuracy_meters,
        accuracy_acceptable=accuracy_acceptable,
        accuracy_warning=accuracy_warning,
        matched_buildings=matched_codes,
        matched_building_names=matched_names,
        inside_any_building=inside_any,
        checked_only_enabled=only_enabled,
        status_label=status_label,
    )


@router.get("/export")
async def export_geofences(db: AsyncIOMotorDatabase = Depends(get_db)) -> dict:
    """Export all BVRIT campus geofences in both Leaflet [lat, lng] and GeoJSON [lng, lat] formats."""
    buildings = await list_buildings(db)
    return {
        "campus": "B V Raju Institute of Technology (BVRIT), Narsapur",
        "exported_at_utc": datetime.now(timezone.utc).isoformat(),
        "coordinate_convention": "buildings[].coordinates uses [lat, lng]; buildings[].geojson uses [lng, lat]",
        "buildings": [b.model_dump() for b in buildings],
    }


@router.post("/import")
async def import_geofences(
    payload: GeofenceImportPayload,
    db: AsyncIOMotorDatabase = Depends(get_db),
    current_user: dict = Depends(require_roles(UserRole.HOD, UserRole.ADMIN)),
) -> dict:
    """Import campus building geofences from JSON (HOD/Admin only)."""
    now = datetime.now(timezone.utc)
    if payload.replace_existing:
        await db["buildings"].delete_many({})

    inserted = 0
    updated = 0
    for b in payload.buildings:
        code = b.code.strip().upper().replace(" ", "_")
        if len(b.coordinates) < 3:
            raise AppError(422, "INVALID_POLYGON", f"Building '{code}' has fewer than 3 coordinates.")

        existing = await db["buildings"].find_one({"code": code})
        doc_fields = {
            "code": code,
            "name": b.name.strip(),
            "color": b.color,
            "enabled": b.enabled,
            "validation_status": b.validation_status.value,
            "coordinates": b.coordinates,
            "notes": b.notes,
            "updated_at": now,
        }
        if existing:
            await db["buildings"].update_one({"_id": existing["_id"]}, {"$set": doc_fields})
            updated += 1
        else:
            doc_fields["created_at"] = now
            await db["buildings"].insert_one(doc_fields)
            inserted += 1

    await record_audit_log(
        db,
        action="GEOFENCE_JSON_IMPORTED",
        resource_type="building",
        actor=current_user,
        details={"inserted": inserted, "updated": updated, "replace_existing": payload.replace_existing},
    )
    return {"inserted": inserted, "updated": updated, "total_processed": inserted + updated}
