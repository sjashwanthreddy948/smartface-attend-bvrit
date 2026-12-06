"""HOD/Admin CRT attendance session management endpoints."""

from datetime import datetime, timezone
import secrets
from typing import List, Optional
from bson import ObjectId
from fastapi import APIRouter, Depends, Query
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.api.deps import get_db, require_roles
from app.core.exceptions import AppError
from app.models.attendance import (
    AttendanceStatus,
    SessionCreate,
    SessionOut,
    SessionReopenRequest,
    SessionStatus,
)
from app.models.user import UserRole
from app.services.audit_service import record_audit_log
from app.services.realtime import live_broadcaster

router = APIRouter(prefix="/sessions", tags=["sessions"])


def _to_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


async def _serialize_session(doc: dict, db: AsyncIOMotorDatabase) -> SessionOut:
    sid = str(doc["_id"])
    present_count = await db["attendance_records"].count_documents(
        {"session_id": sid, "status": AttendanceStatus.PRESENT.value}
    )
    pending_count = await db["attendance_records"].count_documents(
        {"session_id": sid, "status": AttendanceStatus.PENDING.value}
    )
    failed_count = await db["verification_attempts"].count_documents(
        {"session_id": sid, "outcome": AttendanceStatus.FAILED.value}
    )
    return SessionOut(
        id=sid,
        session_code=doc["session_code"],
        title=doc["title"],
        branch=doc["branch"],
        academic_year=doc["academic_year"],
        sections=doc.get("sections", []),
        building_id=doc["building_id"],
        building_name=doc["building_name"],
        seminar_hall_id=doc.get("seminar_hall_id"),
        seminar_hall_name=doc.get("seminar_hall_name"),
        start_time=doc["start_time"],
        end_time=doc["end_time"],
        attendance_window_minutes=doc.get("attendance_window_minutes"),
        require_biometric=doc.get("require_biometric", False),
        status=SessionStatus(doc["status"]),
        present_count=present_count,
        pending_count=pending_count,
        failed_count=failed_count,
        created_at=doc["created_at"],
        updated_at=doc["updated_at"],
    )


@router.get("", response_model=List[SessionOut])
async def list_sessions(
    status: Optional[str] = Query(default=None),
    branch: Optional[str] = Query(default=None),
    db: AsyncIOMotorDatabase = Depends(get_db),
    _actor: dict = Depends(require_roles(UserRole.HOD, UserRole.ADMIN)),
) -> List[SessionOut]:
    """List CRT attendance sessions (HOD/Admin only)."""
    query: dict = {}
    if status:
        query["status"] = status
    if branch:
        query["branch"] = branch.strip().upper()
    docs = await db["attendance_sessions"].find(query).sort("created_at", -1).to_list(length=200)
    return [await _serialize_session(d, db) for d in docs]


@router.post("", response_model=SessionOut, status_code=201)
async def create_session(
    payload: SessionCreate,
    db: AsyncIOMotorDatabase = Depends(get_db),
    actor: dict = Depends(require_roles(UserRole.HOD, UserRole.ADMIN)),
) -> SessionOut:
    """Create a CRT attendance session bound to a specific BVRIT building (HOD/Admin only)."""
    start_utc = _to_utc(payload.start_time)
    end_utc = _to_utc(payload.end_time)
    if end_utc <= start_utc:
        raise AppError(422, "INVALID_TIME_RANGE", "Session end_time must be after start_time.")

    try:
        building_oid = ObjectId(payload.building_id)
    except Exception:
        raise AppError(400, "INVALID_BUILDING_ID", "Invalid building_id.")

    building = await db["buildings"].find_one({"_id": building_oid})
    if not building:
        raise AppError(404, "BUILDING_NOT_FOUND", "Authorized building not found.")

    hall_name = None
    if payload.seminar_hall_id:
        try:
            hall_oid = ObjectId(payload.seminar_hall_id)
        except Exception:
            raise AppError(400, "INVALID_SEMINAR_HALL_ID", "Invalid seminar_hall_id.")
        hall = await db["seminar_halls"].find_one(
            {"_id": hall_oid, "building_id": payload.building_id}
        )
        if not hall:
            raise AppError(404, "SEMINAR_HALL_NOT_FOUND", "Seminar hall not found in selected building.")
        hall_name = hall["name"]

    now = datetime.now(timezone.utc)
    session_code = f"CRT-{now.strftime('%Y%m%d')}-{secrets.token_hex(2).upper()}"
    doc = {
        "session_code": session_code,
        "title": payload.title.strip(),
        "branch": payload.branch.strip().upper(),
        "academic_year": payload.academic_year.strip(),
        "sections": [s.strip().upper() for s in payload.sections if s.strip()],
        "building_id": payload.building_id,
        "building_name": building["name"],
        "seminar_hall_id": payload.seminar_hall_id,
        "seminar_hall_name": hall_name,
        "start_time": start_utc,
        "end_time": end_utc,
        "attendance_window_minutes": payload.attendance_window_minutes,
        "require_biometric": payload.require_biometric,
        "status": SessionStatus.ACTIVE.value if payload.auto_activate else SessionStatus.SCHEDULED.value,
        "created_by": actor["email"],
        "created_at": now,
        "updated_at": now,
    }
    res = await db["attendance_sessions"].insert_one(doc)
    doc["_id"] = res.inserted_id

    await record_audit_log(
        db,
        action="CRT_SESSION_CREATED",
        resource_type="attendance_session",
        resource_id=str(res.inserted_id),
        actor=actor,
        details={"session_code": session_code, "building": building["name"], "status": doc["status"]},
    )
    return await _serialize_session(doc, db)


@router.post("/{session_id}/activate", response_model=SessionOut)
async def activate_session(
    session_id: str,
    db: AsyncIOMotorDatabase = Depends(get_db),
    actor: dict = Depends(require_roles(UserRole.HOD, UserRole.ADMIN)),
) -> SessionOut:
    """Activate a scheduled session."""
    try:
        oid = ObjectId(session_id)
    except Exception:
        raise AppError(400, "INVALID_ID", "Invalid session ID.")

    session = await db["attendance_sessions"].find_one({"_id": oid})
    if not session:
        raise AppError(404, "SESSION_NOT_FOUND", "Session not found.")
    if session["status"] == SessionStatus.CLOSED.value:
        raise AppError(409, "USE_REOPEN", "Closed sessions must be reopened with an audited reason.")

    await db["attendance_sessions"].update_one(
        {"_id": oid},
        {"$set": {"status": SessionStatus.ACTIVE.value, "updated_at": datetime.now(timezone.utc)}},
    )
    await record_audit_log(
        db,
        action="CRT_SESSION_ACTIVATED",
        resource_type="attendance_session",
        resource_id=session_id,
        actor=actor,
    )
    updated = await db["attendance_sessions"].find_one({"_id": oid})
    out = await _serialize_session(updated, db)
    await live_broadcaster.broadcast_event("session_updated", {"session_id": session_id, "status": out.status.value})
    return out


@router.post("/{session_id}/close", response_model=SessionOut)
async def close_session(
    session_id: str,
    db: AsyncIOMotorDatabase = Depends(get_db),
    actor: dict = Depends(require_roles(UserRole.HOD, UserRole.ADMIN)),
) -> SessionOut:
    """Close an active CRT session."""
    try:
        oid = ObjectId(session_id)
    except Exception:
        raise AppError(400, "INVALID_ID", "Invalid session ID.")

    session = await db["attendance_sessions"].find_one({"_id": oid})
    if not session:
        raise AppError(404, "SESSION_NOT_FOUND", "Session not found.")

    await db["attendance_sessions"].update_one(
        {"_id": oid},
        {"$set": {"status": SessionStatus.CLOSED.value, "updated_at": datetime.now(timezone.utc)}},
    )
    await record_audit_log(
        db,
        action="CRT_SESSION_CLOSED",
        resource_type="attendance_session",
        resource_id=session_id,
        actor=actor,
    )
    updated = await db["attendance_sessions"].find_one({"_id": oid})
    out = await _serialize_session(updated, db)
    await live_broadcaster.broadcast_event("session_updated", {"session_id": session_id, "status": out.status.value})
    return out


@router.post("/{session_id}/reopen", response_model=SessionOut)
async def reopen_session(
    session_id: str,
    payload: SessionReopenRequest,
    db: AsyncIOMotorDatabase = Depends(get_db),
    actor: dict = Depends(require_roles(UserRole.HOD, UserRole.ADMIN)),
) -> SessionOut:
    """Reopen a closed CRT session via an explicitly audited HOD/Admin action."""
    try:
        oid = ObjectId(session_id)
    except Exception:
        raise AppError(400, "INVALID_ID", "Invalid session ID.")

    session = await db["attendance_sessions"].find_one({"_id": oid})
    if not session:
        raise AppError(404, "SESSION_NOT_FOUND", "Session not found.")

    await db["attendance_sessions"].update_one(
        {"_id": oid},
        {"$set": {"status": SessionStatus.ACTIVE.value, "updated_at": datetime.now(timezone.utc)}},
    )
    await record_audit_log(
        db,
        action="CRT_SESSION_REOPENED",
        resource_type="attendance_session",
        resource_id=session_id,
        actor=actor,
        details={"reason": payload.reason.strip(), "session_code": session["session_code"]},
    )
    updated = await db["attendance_sessions"].find_one({"_id": oid})
    out = await _serialize_session(updated, db)
    await live_broadcaster.broadcast_event("session_updated", {"session_id": session_id, "status": out.status.value})
    return out
