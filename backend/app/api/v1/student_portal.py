"""Student-scoped portal endpoints (students can only access their own records)."""

from datetime import datetime, timedelta, timezone
from typing import List, Optional
from bson import ObjectId
from fastapi import APIRouter, Depends
from motor.motor_asyncio import AsyncIOMotorDatabase
from pydantic import BaseModel, Field

from app.api.deps import get_db, require_roles
from app.core.config import get_settings
from app.core.exceptions import AppError
from app.models.attendance import (
    AttendanceRecordOut,
    AttendanceStatus,
    MarkAttendanceRequest,
    SessionStatus,
    StudentActiveSessionOut,
)
from app.models.student import EnrollmentStatus, FaceEnrollmentStatus, StudentOut
from app.models.user import UserRole
from app.services.anomaly_engine import evaluate_attendance_anomalies
from app.services.audit_service import record_audit_log
from app.services.biometric_adapter import evaluate_biometric_verification
from app.services.geometry import point_in_polygon
from app.services.realtime import live_broadcaster

router = APIRouter(prefix="/student", tags=["student-portal"])


class CorrectionRequestCreate(BaseModel):
    session_code: Optional[str] = Field(default=None, max_length=64)
    reason: str = Field(..., min_length=10, max_length=500)


class CorrectionRequestOut(BaseModel):
    id: str
    student_id: str
    roll_number: str
    session_code: Optional[str] = None
    reason: str
    status: str
    created_at: datetime


@router.get("/profile", response_model=StudentOut)
async def get_my_student_profile(
    current_user: dict = Depends(require_roles(UserRole.STUDENT)),
) -> StudentOut:
    """Return ONLY the authenticated student's own profile."""
    s = current_user["student_doc"]
    return StudentOut(
        id=str(s["_id"]),
        roll_number=s["roll_number"],
        full_name=s["full_name"],
        college_email=s["college_email"],
        branch=s["branch"],
        academic_year=s["academic_year"],
        section=s["section"],
        enrollment_status=EnrollmentStatus(s.get("enrollment_status", EnrollmentStatus.ACTIVE.value)),
        photograph_ref=s.get("photograph_ref"),
        face_enrollment_status=FaceEnrollmentStatus(
            s.get("face_enrollment_status", FaceEnrollmentStatus.NOT_ENROLLED.value)
        ),
        created_at=s["created_at"],
        updated_at=s["updated_at"],
    )


@router.get("/correction-requests", response_model=List[CorrectionRequestOut])
async def list_my_correction_requests(
    db: AsyncIOMotorDatabase = Depends(get_db),
    current_user: dict = Depends(require_roles(UserRole.STUDENT)),
) -> List[CorrectionRequestOut]:
    """Return ONLY the authenticated student's own correction requests."""
    sid = str(current_user["_id"])
    docs = (
        await db["correction_requests"]
        .find({"student_id": sid})
        .sort("created_at", -1)
        .to_list(length=100)
    )
    return [
        CorrectionRequestOut(
            id=str(d["_id"]),
            student_id=d["student_id"],
            roll_number=d["roll_number"],
            session_code=d.get("session_code"),
            reason=d["reason"],
            status=d["status"],
            created_at=d["created_at"],
        )
        for d in docs
    ]


@router.post("/correction-requests", response_model=CorrectionRequestOut, status_code=201)
async def submit_correction_request(
    payload: CorrectionRequestCreate,
    db: AsyncIOMotorDatabase = Depends(get_db),
    current_user: dict = Depends(require_roles(UserRole.STUDENT)),
) -> CorrectionRequestOut:
    """Submit an attendance correction request for HOD review."""
    now = datetime.now(timezone.utc)
    doc = {
        "student_id": str(current_user["_id"]),
        "roll_number": current_user["roll_number"],
        "session_code": payload.session_code.strip() if payload.session_code else None,
        "reason": payload.reason.strip(),
        "status": "Pending review",
        "created_at": now,
    }
    res = await db["correction_requests"].insert_one(doc)
    await record_audit_log(
        db,
        action="CORRECTION_REQUEST_SUBMITTED",
        resource_type="correction_request",
        resource_id=str(res.inserted_id),
        actor=current_user,
        details={"roll_number": current_user["roll_number"]},
    )
    return CorrectionRequestOut(
        id=str(res.inserted_id),
        student_id=doc["student_id"],
        roll_number=doc["roll_number"],
        session_code=doc["session_code"],
        reason=doc["reason"],
        status=doc["status"],
        created_at=now,
    )


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _is_student_eligible(student: dict, session: dict) -> bool:
    if student.get("branch") != session.get("branch"):
        return False
    if str(student.get("academic_year")) != str(session.get("academic_year")):
        return False
    sections = session.get("sections") or []
    if sections and student.get("section") not in sections:
        return False
    return True


@router.get("/sessions/active", response_model=List[StudentActiveSessionOut])
async def list_active_eligible_sessions(
    db: AsyncIOMotorDatabase = Depends(get_db),
    current_user: dict = Depends(require_roles(UserRole.STUDENT)),
) -> List[StudentActiveSessionOut]:
    """Return active CRT sessions eligible for the authenticated student."""
    student = current_user["student_doc"]
    sid = str(current_user["_id"])
    now = datetime.now(timezone.utc)

    docs = (
        await db["attendance_sessions"]
        .find({"status": SessionStatus.ACTIVE.value, "branch": student["branch"]})
        .sort("start_time", -1)
        .to_list(length=100)
    )

    results: List[StudentActiveSessionOut] = []
    for s in docs:
        if not _is_student_eligible(student, s):
            continue
        if _ensure_utc(s["end_time"]) < now:
            continue
        rec = await db["attendance_records"].find_one({"student_id": sid, "session_id": str(s["_id"])})
        results.append(
            StudentActiveSessionOut(
                id=str(s["_id"]),
                session_code=s["session_code"],
                title=s["title"],
                branch=s["branch"],
                academic_year=s["academic_year"],
                sections=s.get("sections", []),
                building_id=s["building_id"],
                building_name=s["building_name"],
                seminar_hall_name=s.get("seminar_hall_name"),
                start_time=s["start_time"],
                end_time=s["end_time"],
                require_biometric=s.get("require_biometric", False),
                my_attendance_status=AttendanceStatus(rec["status"]) if rec else None,
            )
        )
    return results


@router.get("/attendance-history", response_model=List[AttendanceRecordOut])
async def list_my_attendance_history(
    db: AsyncIOMotorDatabase = Depends(get_db),
    current_user: dict = Depends(require_roles(UserRole.STUDENT)),
) -> List[AttendanceRecordOut]:
    """Return ONLY the authenticated student's personal attendance records."""
    sid = str(current_user["_id"])
    docs = (
        await db["attendance_records"]
        .find({"student_id": sid})
        .sort("timestamp", -1)
        .to_list(length=500)
    )
    return [
        AttendanceRecordOut(
            id=str(d["_id"]),
            session_id=d["session_id"],
            session_code=d["session_code"],
            session_title=d["session_title"],
            student_id=d["student_id"],
            roll_number=d["roll_number"],
            student_name=d["student_name"],
            building_id=d["building_id"],
            building_name=d["building_name"],
            status=AttendanceStatus(d["status"]),
            lat=d["lat"],
            lng=d["lng"],
            accuracy_meters=d.get("accuracy_meters"),
            inside_geofence=d["inside_geofence"],
            biometric_status=d["biometric_status"],
            risk_score=d["risk_score"],
            signals=d.get("signals", []),
            message=d["message"],
            timestamp=d["timestamp"],
        )
        for d in docs
    ]


@router.post("/sessions/{session_id}/mark-attendance", response_model=AttendanceRecordOut)
async def mark_attendance(
    session_id: str,
    payload: MarkAttendanceRequest,
    db: AsyncIOMotorDatabase = Depends(get_db),
    current_user: dict = Depends(require_roles(UserRole.STUDENT)),
) -> AttendanceRecordOut:
    """
    Server-enforced student attendance submission:
    - Uses server-generated UTC timestamp
    - Enforces session status, timing window, student eligibility, and building geofence
    - Prevents duplicate accepted attendance
    - Evaluates biometric adapter, GPS accuracy, and multi-signal anomalies
    """
    settings = get_settings()
    student = current_user["student_doc"]
    sid = str(current_user["_id"])
    now = datetime.now(timezone.utc)

    try:
        sess_oid = ObjectId(session_id)
    except Exception:
        raise AppError(400, "INVALID_ID", "Invalid session ID.")

    session = await db["attendance_sessions"].find_one({"_id": sess_oid})
    if not session:
        raise AppError(404, "SESSION_NOT_FOUND", "Attendance session not found.")

    if session["status"] != SessionStatus.ACTIVE.value:
        raise AppError(409, "SESSION_NOT_ACTIVE", "This attendance session is not active.")

    start_utc = _ensure_utc(session["start_time"])
    end_utc = _ensure_utc(session["end_time"])
    if now < start_utc or now > end_utc:
        raise AppError(409, "SESSION_OUTSIDE_TIME_WINDOW", "Current server time is outside the session schedule.")

    win_mins = session.get("attendance_window_minutes")
    if win_mins is not None and now > start_utc + timedelta(minutes=win_mins):
        raise AppError(409, "ATTENDANCE_WINDOW_CLOSED", "The attendance marking window for this session has closed.")

    if not _is_student_eligible(student, session):
        raise AppError(403, "NOT_ELIGIBLE", "You are not eligible for this branch/year/section session.")

    existing_rec = await db["attendance_records"].find_one({"student_id": sid, "session_id": session_id})
    if existing_rec and existing_rec.get("status") == AttendanceStatus.PRESENT.value:
        raise AppError(409, "DUPLICATE_ATTENDANCE", "Attendance has already been accepted for this session.")

    building = await db["buildings"].find_one({"_id": ObjectId(session["building_id"])})
    if not building:
        raise AppError(500, "BUILDING_MISSING", "Authorized building configuration missing.")

    inside_geofence = point_in_polygon(payload.lat, payload.lng, building["coordinates"])

    # Device reuse check across other students in the same session
    device_reused = False
    if payload.device_fingerprint:
        other_device = await db["verification_attempts"].find_one(
            {
                "session_id": session_id,
                "device_fingerprint": payload.device_fingerprint,
                "student_id": {"$ne": sid},
            }
        )
        device_reused = other_device is not None

    prior_failures = await db["verification_attempts"].count_documents(
        {
            "session_id": session_id,
            "student_id": sid,
            "outcome": AttendanceStatus.FAILED.value,
        }
    )

    bio = evaluate_biometric_verification(
        face_enrollment_status=student.get("face_enrollment_status", "Not enrolled"),
        has_enrolled_photo=bool(student.get("photograph_ref")),
        biometric_consent_given=payload.biometric_consent_given,
        require_biometric=session.get("require_biometric", False),
        live_photo_captured=payload.live_photo_captured,
        blink_detected=payload.blink_detected,
    )
    bio_blocking = session.get("require_biometric", False) and not bio.verified

    anomaly = evaluate_attendance_anomalies(
        inside_geofence=inside_geofence,
        accuracy_meters=payload.accuracy_meters,
        max_accuracy_threshold=settings.MAX_ACCEPTABLE_GPS_ACCURACY_METERS,
        target_accuracy_threshold=settings.DEFAULT_GPS_ACCURACY_THRESHOLD_METERS,
        device_reused_by_other_student=device_reused,
        recent_failed_attempts=prior_failures,
        biometric_failed=bio_blocking,
    )

    low_accuracy_unacceptable = (
        payload.accuracy_meters is not None
        and payload.accuracy_meters > settings.MAX_ACCEPTABLE_GPS_ACCURACY_METERS
    )

    if not inside_geofence:
        outcome = AttendanceStatus.FAILED
        message = f"Location is outside {building['name']}. Move inside the authorized building and retry."
    elif low_accuracy_unacceptable or bio_blocking or device_reused:
        outcome = AttendanceStatus.PENDING
        message = (
            "Submission recorded for HOD manual review: "
            + ("; ".join(anomaly.signals) if anomaly.signals else bio.message)
        )
    else:
        outcome = AttendanceStatus.PRESENT
        message = f"Attendance accepted for {building['name']}."

    # Always log verification attempt
    await db["verification_attempts"].insert_one(
        {
            "session_id": session_id,
            "student_id": sid,
            "roll_number": student["roll_number"],
            "building_id": session["building_id"],
            "lat": payload.lat,
            "lng": payload.lng,
            "accuracy_meters": payload.accuracy_meters,
            "inside_geofence": inside_geofence,
            "device_fingerprint": payload.device_fingerprint,
            "biometric_status": bio.status,
            "outcome": outcome.value,
            "risk_score": anomaly.risk_score,
            "signals": anomaly.signals,
            "timestamp": now,
        }
    )

    # Create suspicious event if risk signals detected
    if anomaly.signals:
        await db["suspicious_events"].insert_one(
            {
                "session_id": session_id,
                "session_code": session["session_code"],
                "session_title": session["title"],
                "student_id": sid,
                "roll_number": student["roll_number"],
                "student_name": student["full_name"],
                "building_id": session["building_id"],
                "building_name": building["name"],
                "lat": payload.lat,
                "lng": payload.lng,
                "accuracy_meters": payload.accuracy_meters,
                "verification_result": outcome.value,
                "device_reuse_indicator": device_reused,
                "signals": anomaly.signals,
                "reason_summary": anomaly.reason_summary,
                "risk_score": anomaly.risk_score,
                "review_status": anomaly.review_status.value,
                "timestamp": now,
            }
        )

    rec_fields = {
        "session_id": session_id,
        "session_code": session["session_code"],
        "session_title": session["title"],
        "student_id": sid,
        "roll_number": student["roll_number"],
        "student_name": student["full_name"],
        "building_id": session["building_id"],
        "building_name": building["name"],
        "status": outcome.value,
        "lat": payload.lat,
        "lng": payload.lng,
        "accuracy_meters": payload.accuracy_meters,
        "inside_geofence": inside_geofence,
        "biometric_status": bio.status,
        "risk_score": anomaly.risk_score,
        "signals": anomaly.signals,
        "message": message,
        "timestamp": now,
    }

    if existing_rec:
        await db["attendance_records"].update_one({"_id": existing_rec["_id"]}, {"$set": rec_fields})
        rec_id = str(existing_rec["_id"])
    else:
        ins = await db["attendance_records"].insert_one(rec_fields)
        rec_id = str(ins.inserted_id)

    await live_broadcaster.broadcast_event(
        "attendance_attempt",
        {
            "id": rec_id,
            "session_id": session_id,
            "session_code": session["session_code"],
            "session_title": session["title"],
            "roll_number": student["roll_number"],
            "student_name": student["full_name"],
            "building_name": building["name"],
            "status": outcome.value,
            "risk_score": anomaly.risk_score,
            "signals": anomaly.signals,
            "timestamp": now.isoformat(),
        },
    )

    return AttendanceRecordOut(id=rec_id, **rec_fields)
