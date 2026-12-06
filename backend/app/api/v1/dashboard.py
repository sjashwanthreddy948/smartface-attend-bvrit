"""HOD Attendance Intelligence Dashboard, Live WebSocket, Missing Students, Review Centre, Analytics, Reports & Audit Logs."""

from collections import defaultdict
import csv
from datetime import datetime, timedelta, timezone
import io
from typing import Any, Dict, List, Optional
from zoneinfo import ZoneInfo

from bson import ObjectId
from fastapi import APIRouter, Depends, Query, WebSocket, WebSocketDisconnect
from fastapi.responses import StreamingResponse
from motor.motor_asyncio import AsyncIOMotorDatabase
from openpyxl import Workbook
from pydantic import BaseModel, Field

from app.api.deps import get_db, require_roles
from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.security import decode_access_token
from app.db.mongodb import get_database
from app.models.attendance import AttendanceStatus, SessionStatus, SuspiciousReviewStatus
from app.models.student import EnrollmentStatus
from app.models.user import UserRole
from app.services.audit_service import record_audit_log
from app.services.realtime import live_broadcaster

IST = ZoneInfo("Asia/Kolkata")
router = APIRouter(tags=["dashboard"])


def _to_ist_str(dt: Optional[datetime]) -> str:
    if dt is None:
        return ""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(IST).strftime("%Y-%m-%d %H:%M:%S IST")


def _student_matches_session(student: dict, session: dict) -> bool:
    if student.get("enrollment_status") != EnrollmentStatus.ACTIVE.value:
        return False
    if student.get("branch") != session.get("branch"):
        return False
    if student.get("academic_year") != session.get("academic_year"):
        return False
    sections = session.get("sections") or []
    if sections and student.get("section") not in sections:
        return False
    return True


def _risk_level_from_score(score: int) -> str:
    if score >= 60:
        return "high"
    if score >= 25:
        return "medium"
    return "low"


class ReviewDecisionRequest(BaseModel):
    new_status: SuspiciousReviewStatus
    action_type: str = Field(
        ...,
        pattern="^(clear_false_positive|request_reverification|confirm_policy_violation|approve_attendance|mark_excused)$",
    )
    reason: str = Field(..., min_length=3, max_length=200)
    comments: Optional[str] = Field(default=None, max_length=500)


class CorrectionReviewRequest(BaseModel):
    decision: str = Field(..., pattern="^(Approved|Rejected)$")
    comments: Optional[str] = Field(default=None, max_length=500)


# ---------------------------------------------------------------------------
# WebSocket Live Attendance Stream
# ---------------------------------------------------------------------------


@router.websocket("/ws/live-attendance")
async def live_attendance_websocket(websocket: WebSocket) -> None:
    """Real-time WebSocket stream for HOD/Admin live attendance monitoring."""
    settings = get_settings()
    token = websocket.cookies.get(settings.COOKIE_NAME) or websocket.query_params.get("token")
    if not token:
        await websocket.close(code=1008)
        return

    payload = decode_access_token(token)
    if not payload or payload.get("role") not in (UserRole.HOD.value, UserRole.ADMIN.value):
        await websocket.close(code=1008)
        return

    await live_broadcaster.connect(websocket)
    try:
        db = get_database()
        active_count = await db["attendance_sessions"].count_documents(
            {"status": SessionStatus.ACTIVE.value}
        )
        await websocket.send_json(
            {
                "type": "connected",
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "payload": {"active_sessions": active_count},
            }
        )
        while True:
            # Keep connection alive; ignore client pings/messages
            await websocket.receive_text()
    except WebSocketDisconnect:
        live_broadcaster.disconnect(websocket)
    except Exception:
        live_broadcaster.disconnect(websocket)


# ---------------------------------------------------------------------------
# 10.1 Dashboard Summary Cards
# ---------------------------------------------------------------------------


@router.get("/dashboard/summary")
async def get_dashboard_summary(
    session_id: Optional[str] = Query(default=None),
    db: AsyncIOMotorDatabase = Depends(get_db),
    _actor: dict = Depends(require_roles(UserRole.HOD, UserRole.ADMIN)),
) -> Dict[str, Any]:
    """Compute real-time HOD dashboard summary metrics from MongoDB."""
    total_registered_students = await db["students"].count_documents({})
    active_sessions_list = await db["attendance_sessions"].find(
        {"status": SessionStatus.ACTIVE.value}
    ).to_list(length=100)
    active_sessions_count = len(active_sessions_list)

    all_students = await db["students"].find({}).to_list(length=5000)

    target_sessions: List[dict] = []
    if session_id:
        try:
            s_doc = await db["attendance_sessions"].find_one({"_id": ObjectId(session_id)})
        except Exception:
            raise AppError(400, "INVALID_SESSION_ID", "Invalid session_id.")
        if s_doc:
            target_sessions = [s_doc]
    elif active_sessions_list:
        target_sessions = active_sessions_list
    else:
        latest = await db["attendance_sessions"].find({}).sort("created_at", -1).limit(1).to_list(length=1)
        target_sessions = latest

    eligible_ids: set[str] = set()
    session_ids: List[str] = []
    for sess in target_sessions:
        session_ids.append(str(sess["_id"]))
        for stu in all_students:
            if _student_matches_session(stu, sess):
                eligible_ids.add(str(stu["_id"]))

    present_count = 0
    pending_count = 0
    absent_count = 0
    failed_count = 0
    excused_count = 0

    if session_ids:
        records = await db["attendance_records"].find(
            {"session_id": {"$in": session_ids}}
        ).to_list(length=10000)
        present_ids = {r["student_id"] for r in records if r["status"] == AttendanceStatus.PRESENT.value}
        excused_ids = {r["student_id"] for r in records if r["status"] == AttendanceStatus.EXCUSED.value}
        pending_ids = {
            r["student_id"]
            for r in records
            if r["status"] == AttendanceStatus.PENDING.value
            and r["student_id"] not in present_ids
            and r["student_id"] not in excused_ids
        }
        failed_ids = {
            r["student_id"]
            for r in records
            if r["status"] == AttendanceStatus.FAILED.value
            and r["student_id"] not in present_ids
            and r["student_id"] not in excused_ids
        }

        present_count = len(present_ids)
        excused_count = len(excused_ids)
        pending_count = len(pending_ids)
        failed_count = len(failed_ids)

        # Only count unrecorded students as Absent when all target sessions are closed;
        # while a session is Active, unrecorded eligible students remain Pending.
        any_active = any(s.get("status") == SessionStatus.ACTIVE.value for s in target_sessions)
        accounted = present_ids | excused_ids | pending_ids | failed_ids
        unrecorded = len(eligible_ids - accounted)
        if any_active:
            pending_count += unrecorded
        else:
            absent_count = unrecorded

    flagged_attempts = await db["suspicious_events"].count_documents(
        {
            "review_status": {
                "$in": [
                    SuspiciousReviewStatus.NEEDS_REVIEW.value,
                    SuspiciousReviewStatus.HIGH_PRIORITY.value,
                ]
            }
        }
    )

    total_eligible = len(eligible_ids)
    attendance_percentage = (
        round(((present_count + excused_count) / total_eligible) * 100.0, 1)
        if total_eligible > 0
        else 0.0
    )

    face_completed = sum(
        1 for s in all_students if s.get("face_enrollment_status") in ("Completed", "Enrolled")
    )
    face_pending = total_registered_students - face_completed
    failed_gps_checks = await db["verification_attempts"].count_documents({"inside_geofence": False})
    face_failures = await db["verification_attempts"].count_documents(
        {"biometric_status": {"$in": ["failed", "service_unconfigured", "enrollment_pending"]}}
    )
    successful_checkpoints = await db["qr_checkpoint_records"].count_documents({})

    return {
        "total_registered_students": total_registered_students,
        "total_eligible_students": total_eligible,
        "present_students": present_count,
        "absent_students": absent_count,
        "pending_attendance": pending_count,
        "failed_attempts": failed_count,
        "excused_students": excused_count,
        "flagged_attempts": flagged_attempts,
        "attendance_percentage": attendance_percentage,
        "active_sessions": active_sessions_count,
        "scope_session_count": len(target_sessions),
        "face_enrollment_completed": face_completed,
        "face_enrollment_pending": face_pending,
        "failed_gps_checks": failed_gps_checks,
        "face_verification_failures": face_failures,
        "successful_checkpoints": successful_checkpoints,
        "last_updated_utc": datetime.now(timezone.utc).isoformat(),
    }


# ---------------------------------------------------------------------------
# 10.2 Live Monitoring Snapshot
# ---------------------------------------------------------------------------


@router.get("/dashboard/live")
async def get_live_monitor(
    db: AsyncIOMotorDatabase = Depends(get_db),
    _actor: dict = Depends(require_roles(UserRole.HOD, UserRole.ADMIN)),
) -> Dict[str, Any]:
    """Live snapshot of active CRT sessions, building-wise counts, and recent attendance events."""
    active_sessions = await db["attendance_sessions"].find(
        {"status": SessionStatus.ACTIVE.value}
    ).sort("start_time", -1).to_list(length=50)

    active_ids = [str(s["_id"]) for s in active_sessions]
    records = (
        await db["attendance_records"].find({"session_id": {"$in": active_ids}}).to_list(length=5000)
        if active_ids
        else []
    )

    present_total = sum(1 for r in records if r["status"] == AttendanceStatus.PRESENT.value)
    pending_total = sum(1 for r in records if r["status"] == AttendanceStatus.PENDING.value)
    failed_total = sum(1 for r in records if r["status"] == AttendanceStatus.FAILED.value)

    building_map: Dict[str, Dict[str, Any]] = {}
    for s in active_sessions:
        bid = s["building_id"]
        if bid not in building_map:
            building_map[bid] = {
                "building_id": bid,
                "building_name": s["building_name"],
                "active_sessions": 0,
                "present": 0,
                "pending": 0,
                "failed": 0,
            }
        building_map[bid]["active_sessions"] += 1

    for r in records:
        bid = r.get("building_id")
        if bid in building_map:
            if r["status"] == AttendanceStatus.PRESENT.value:
                building_map[bid]["present"] += 1
            elif r["status"] == AttendanceStatus.PENDING.value:
                building_map[bid]["pending"] += 1
            elif r["status"] == AttendanceStatus.FAILED.value:
                building_map[bid]["failed"] += 1

    recent_events = (
        await db["attendance_records"].find({}).sort("timestamp", -1).limit(30).to_list(length=30)
    )

    return {
        "active_sessions": [
            {
                "id": str(s["_id"]),
                "session_code": s["session_code"],
                "title": s["title"],
                "branch": s["branch"],
                "academic_year": s["academic_year"],
                "sections": s.get("sections", []),
                "building_name": s["building_name"],
                "seminar_hall_name": s.get("seminar_hall_name"),
                "start_time": s["start_time"],
                "end_time": s["end_time"],
            }
            for s in active_sessions
        ],
        "counts": {
            "accepted": present_total,
            "pending": pending_total,
            "failed": failed_total,
        },
        "building_wise": list(building_map.values()),
        "recent_events": [
            {
                "id": str(e["_id"]),
                "session_code": e["session_code"],
                "session_title": e["session_title"],
                "roll_number": e["roll_number"],
                "student_name": e["student_name"],
                "building_name": e["building_name"],
                "status": e["status"],
                "risk_score": e.get("risk_score", 0),
                "signals": e.get("signals", []),
                "timestamp": e["timestamp"],
            }
            for e in recent_events
        ],
        "last_updated_utc": datetime.now(timezone.utc).isoformat(),
    }


# ---------------------------------------------------------------------------
# 10.3 Missing Student Intelligence
# ---------------------------------------------------------------------------


async def _compute_missing_students(
    db: AsyncIOMotorDatabase,
    session_id: Optional[str] = None,
    date_str: Optional[str] = None,
    branch: Optional[str] = None,
    academic_year: Optional[str] = None,
    section: Optional[str] = None,
    include_provisional: bool = False,
) -> Dict[str, Any]:
    session_query: dict = {}
    if session_id:
        try:
            session_query["_id"] = ObjectId(session_id)
        except Exception:
            raise AppError(400, "INVALID_SESSION_ID", "Invalid session_id.")
    if branch:
        session_query["branch"] = branch.strip().upper()
    if academic_year:
        session_query["academic_year"] = academic_year.strip()

    sessions = await db["attendance_sessions"].find(session_query).sort("start_time", -1).to_list(length=200)
    if date_str:
        sessions = [
            s for s in sessions
            if _to_ist_str(s.get("start_time")).startswith(date_str)
        ]

    students = await db["students"].find({"enrollment_status": EnrollmentStatus.ACTIVE.value}).to_list(length=5000)
    if branch:
        students = [s for s in students if s.get("branch") == branch.strip().upper()]
    if academic_year:
        students = [s for s in students if s.get("academic_year") == academic_year.strip()]
    if section:
        students = [s for s in students if s.get("section") == section.strip().upper()]

    session_ids = [str(s["_id"]) for s in sessions]
    records = (
        await db["attendance_records"].find({"session_id": {"$in": session_ids}}).to_list(length=20000)
        if session_ids
        else []
    )
    attempts = (
        await db["verification_attempts"].find({"session_id": {"$in": session_ids}}).to_list(length=20000)
        if session_ids
        else []
    )

    rec_by_key: Dict[tuple[str, str], dict] = {
        (r["student_id"], r["session_id"]): r for r in records
    }
    latest_attempt_by_key: Dict[tuple[str, str], dict] = {}
    for a in sorted(attempts, key=lambda x: x["timestamp"]):
        latest_attempt_by_key[(a["student_id"], a["session_id"])] = a

    rows: List[Dict[str, Any]] = []
    miss_counter: Dict[str, Dict[str, Any]] = {}

    for sess in sessions:
        sid = str(sess["_id"])
        is_active = sess.get("status") == SessionStatus.ACTIVE.value
        for stu in students:
            if not _student_matches_session(stu, sess):
                continue
            st_id = str(stu["_id"])
            rec = rec_by_key.get((st_id, sid))
            att = latest_attempt_by_key.get((st_id, sid))

            if rec:
                status = rec["status"]
                last_attempt = rec.get("timestamp")
                failure_reason = "; ".join(rec.get("signals", [])) or (
                    rec.get("message") if status == AttendanceStatus.FAILED.value else None
                )
            else:
                last_attempt = att.get("timestamp") if att else None
                failure_reason = "; ".join(att.get("signals", [])) if att else None
                if is_active and not include_provisional:
                    status = AttendanceStatus.PENDING.value
                else:
                    status = AttendanceStatus.ABSENT.value

            if status != AttendanceStatus.PRESENT.value and status != AttendanceStatus.EXCUSED.value:
                rows.append(
                    {
                        "session_id": sid,
                        "session_code": sess["session_code"],
                        "session_title": sess["title"],
                        "session_status": sess["status"],
                        "student_id": st_id,
                        "roll_number": stu["roll_number"],
                        "full_name": stu["full_name"],
                        "branch": stu["branch"],
                        "academic_year": stu["academic_year"],
                        "section": stu["section"],
                        "attendance_status": status,
                        "last_attempt_time": last_attempt,
                        "failure_reason": failure_reason,
                    }
                )
                if status in (AttendanceStatus.ABSENT.value, AttendanceStatus.FAILED.value):
                    if st_id not in miss_counter:
                        miss_counter[st_id] = {
                            "student_id": st_id,
                            "roll_number": stu["roll_number"],
                            "full_name": stu["full_name"],
                            "branch": stu["branch"],
                            "academic_year": stu["academic_year"],
                            "section": stu["section"],
                            "missed_count": 0,
                        }
                    miss_counter[st_id]["missed_count"] += 1

    repeated_absences = sorted(
        [v for v in miss_counter.values() if v["missed_count"] >= 2],
        key=lambda x: x["missed_count"],
        reverse=True,
    )

    return {
        "rows": rows,
        "repeated_absences": repeated_absences,
        "summary": {
            "total_missing_or_pending": len(rows),
            "absent": sum(1 for r in rows if r["attendance_status"] == AttendanceStatus.ABSENT.value),
            "pending": sum(1 for r in rows if r["attendance_status"] == AttendanceStatus.PENDING.value),
            "failed": sum(1 for r in rows if r["attendance_status"] == AttendanceStatus.FAILED.value),
            "repeated_absence_students": len(repeated_absences),
        },
        "include_provisional": include_provisional,
    }


@router.get("/dashboard/missing-students")
async def get_missing_students(
    session_id: Optional[str] = Query(default=None),
    date: Optional[str] = Query(default=None, description="YYYY-MM-DD in IST"),
    branch: Optional[str] = Query(default=None),
    academic_year: Optional[str] = Query(default=None),
    section: Optional[str] = Query(default=None),
    include_provisional: bool = Query(default=False),
    db: AsyncIOMotorDatabase = Depends(get_db),
    _actor: dict = Depends(require_roles(UserRole.HOD, UserRole.ADMIN)),
) -> Dict[str, Any]:
    """Compare eligible student roster against accepted attendance records."""
    return await _compute_missing_students(
        db,
        session_id=session_id,
        date_str=date,
        branch=branch,
        academic_year=academic_year,
        section=section,
        include_provisional=include_provisional,
    )


# ---------------------------------------------------------------------------
# 10.4 & 11 Suspicious Attempts & HOD Review Centre
# ---------------------------------------------------------------------------


@router.get("/dashboard/suspicious-events")
async def list_suspicious_events(
    review_status: Optional[str] = Query(default=None),
    risk_level: Optional[str] = Query(default=None, pattern="^(low|medium|high)$"),
    session_id: Optional[str] = Query(default=None),
    building_id: Optional[str] = Query(default=None),
    db: AsyncIOMotorDatabase = Depends(get_db),
    _actor: dict = Depends(require_roles(UserRole.HOD, UserRole.ADMIN)),
) -> List[Dict[str, Any]]:
    """List explainable suspicious attendance events for HOD review."""
    query: dict = {}
    if review_status:
        query["review_status"] = review_status
    if session_id:
        query["session_id"] = session_id
    if building_id:
        query["building_id"] = building_id

    docs = await db["suspicious_events"].find(query).sort("timestamp", -1).to_list(length=300)
    results = []
    for d in docs:
        level = _risk_level_from_score(d.get("risk_score", 0))
        if risk_level and level != risk_level:
            continue
        results.append(
            {
                "id": str(d["_id"]),
                "session_id": d["session_id"],
                "session_code": d["session_code"],
                "session_title": d["session_title"],
                "student_id": d["student_id"],
                "roll_number": d["roll_number"],
                "student_name": d["student_name"],
                "building_id": d["building_id"],
                "building_name": d["building_name"],
                "lat": d["lat"],
                "lng": d["lng"],
                "accuracy_meters": d.get("accuracy_meters"),
                "verification_result": d["verification_result"],
                "device_reuse_indicator": d.get("device_reuse_indicator", False),
                "signals": d.get("signals", []),
                "reason_summary": d.get("reason_summary", ""),
                "risk_score": d.get("risk_score", 0),
                "risk_level": level,
                "review_status": d["review_status"],
                "timestamp": d["timestamp"],
            }
        )
    return results


@router.get("/dashboard/suspicious-events/{event_id}/history")
async def get_suspicious_event_history(
    event_id: str,
    db: AsyncIOMotorDatabase = Depends(get_db),
    _actor: dict = Depends(require_roles(UserRole.HOD, UserRole.ADMIN)),
) -> List[Dict[str, Any]]:
    """Return auditable review decision history for a suspicious event."""
    docs = (
        await db["review_decisions"]
        .find({"event_id": event_id})
        .sort("created_at", -1)
        .to_list(length=100)
    )
    return [
        {
            "id": str(d["_id"]),
            "event_id": d["event_id"],
            "reviewer_email": d["reviewer_email"],
            "reviewer_role": d["reviewer_role"],
            "previous_status": d["previous_status"],
            "new_status": d["new_status"],
            "action_type": d["action_type"],
            "reason": d["reason"],
            "comments": d.get("comments"),
            "created_at": d["created_at"],
        }
        for d in docs
    ]


@router.post("/dashboard/suspicious-events/{event_id}/review")
async def review_suspicious_event(
    event_id: str,
    payload: ReviewDecisionRequest,
    db: AsyncIOMotorDatabase = Depends(get_db),
    actor: dict = Depends(require_roles(UserRole.HOD, UserRole.ADMIN)),
) -> Dict[str, Any]:
    """Record an audited HOD review decision on a flagged attendance attempt."""
    try:
        oid = ObjectId(event_id)
    except Exception:
        raise AppError(400, "INVALID_EVENT_ID", "Invalid suspicious event ID.")

    event = await db["suspicious_events"].find_one({"_id": oid})
    if not event:
        raise AppError(404, "EVENT_NOT_FOUND", "Suspicious event not found.")

    now = datetime.now(timezone.utc)
    prev_status = event["review_status"]

    await db["suspicious_events"].update_one(
        {"_id": oid},
        {"$set": {"review_status": payload.new_status.value, "updated_at": now}},
    )

    # Optionally update corresponding attendance record when HOD clears/approves or marks excused
    if payload.action_type == "approve_attendance":
        await db["attendance_records"].update_one(
            {"student_id": event["student_id"], "session_id": event["session_id"]},
            {
                "$set": {
                    "status": AttendanceStatus.PRESENT.value,
                    "message": f"Approved after HOD review: {payload.reason}",
                }
            },
        )
    elif payload.action_type == "mark_excused":
        await db["attendance_records"].update_one(
            {"student_id": event["student_id"], "session_id": event["session_id"]},
            {
                "$set": {
                    "status": AttendanceStatus.EXCUSED.value,
                    "message": f"Excused after HOD review: {payload.reason}",
                }
            },
        )
    elif payload.action_type == "confirm_policy_violation":
        await db["attendance_records"].update_one(
            {"student_id": event["student_id"], "session_id": event["session_id"]},
            {
                "$set": {
                    "status": AttendanceStatus.FAILED.value,
                    "message": f"Policy violation confirmed by HOD: {payload.reason}",
                }
            },
        )

    decision_doc = {
        "event_id": event_id,
        "student_id": event["student_id"],
        "roll_number": event["roll_number"],
        "session_id": event["session_id"],
        "reviewer_id": str(actor["_id"]),
        "reviewer_email": actor["email"],
        "reviewer_role": actor["role"],
        "previous_status": prev_status,
        "new_status": payload.new_status.value,
        "action_type": payload.action_type,
        "reason": payload.reason.strip(),
        "comments": payload.comments.strip() if payload.comments else None,
        "created_at": now,
    }
    res = await db["review_decisions"].insert_one(decision_doc)

    await record_audit_log(
        db,
        action="SUSPICIOUS_EVENT_REVIEWED",
        resource_type="suspicious_event",
        resource_id=event_id,
        actor=actor,
        details={
            "previous_status": prev_status,
            "new_status": payload.new_status.value,
            "action_type": payload.action_type,
            "roll_number": event["roll_number"],
            "reason": payload.reason.strip(),
        },
    )

    return {
        "decision_id": str(res.inserted_id),
        "event_id": event_id,
        "previous_status": prev_status,
        "new_status": payload.new_status.value,
        "created_at": now,
    }


@router.get("/dashboard/correction-requests")
async def list_all_correction_requests(
    status: Optional[str] = Query(default=None),
    db: AsyncIOMotorDatabase = Depends(get_db),
    _actor: dict = Depends(require_roles(UserRole.HOD, UserRole.ADMIN)),
) -> List[Dict[str, Any]]:
    """List student attendance correction requests for HOD review."""
    query: dict = {}
    if status:
        query["status"] = status
    docs = await db["correction_requests"].find(query).sort("created_at", -1).to_list(length=200)
    return [
        {
            "id": str(d["_id"]),
            "student_id": d["student_id"],
            "roll_number": d["roll_number"],
            "session_code": d.get("session_code"),
            "reason": d["reason"],
            "status": d["status"],
            "reviewer_comments": d.get("reviewer_comments"),
            "created_at": d["created_at"],
            "reviewed_at": d.get("reviewed_at"),
        }
        for d in docs
    ]


@router.post("/dashboard/correction-requests/{req_id}/review")
async def review_correction_request(
    req_id: str,
    payload: CorrectionReviewRequest,
    db: AsyncIOMotorDatabase = Depends(get_db),
    actor: dict = Depends(require_roles(UserRole.HOD, UserRole.ADMIN)),
) -> Dict[str, Any]:
    """Approve or reject a student's attendance correction request."""
    try:
        oid = ObjectId(req_id)
    except Exception:
        raise AppError(400, "INVALID_ID", "Invalid correction request ID.")

    req_doc = await db["correction_requests"].find_one({"_id": oid})
    if not req_doc:
        raise AppError(404, "NOT_FOUND", "Correction request not found.")

    now = datetime.now(timezone.utc)
    await db["correction_requests"].update_one(
        {"_id": oid},
        {
            "$set": {
                "status": payload.decision,
                "reviewer_comments": payload.comments.strip() if payload.comments else None,
                "reviewer_email": actor["email"],
                "reviewed_at": now,
            }
        },
    )
    await record_audit_log(
        db,
        action="CORRECTION_REQUEST_REVIEWED",
        resource_type="correction_request",
        resource_id=req_id,
        actor=actor,
        details={"decision": payload.decision, "roll_number": req_doc["roll_number"]},
    )
    return {"id": req_id, "status": payload.decision, "reviewed_at": now}


# ---------------------------------------------------------------------------
# 10.5 Attendance Analytics
# ---------------------------------------------------------------------------


async def _compute_analytics(
    db: AsyncIOMotorDatabase,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    branch: Optional[str] = None,
    academic_year: Optional[str] = None,
    section: Optional[str] = None,
    building_id: Optional[str] = None,
    session_id: Optional[str] = None,
    status: Optional[str] = None,
) -> Dict[str, Any]:
    """Compute real attendance analytics across dates, branches, years, sections, and buildings."""
    students = await db["students"].find({}).to_list(length=5000)
    student_by_id = {str(s["_id"]): s for s in students}

    sess_query: dict = {}
    if branch:
        sess_query["branch"] = branch.strip().upper()
    if academic_year:
        sess_query["academic_year"] = academic_year.strip()
    if building_id:
        sess_query["building_id"] = building_id
    if session_id:
        try:
            sess_query["_id"] = ObjectId(session_id)
        except Exception:
            raise AppError(400, "INVALID_SESSION_ID", "Invalid session_id.")

    sessions = await db["attendance_sessions"].find(sess_query).to_list(length=500)
    session_by_id = {str(s["_id"]): s for s in sessions}

    records = await db["attendance_records"].find({}).to_list(length=20000)
    filtered_records: List[dict] = []
    for r in records:
        if r["session_id"] not in session_by_id:
            continue
        stu = student_by_id.get(r["student_id"])
        if section and (not stu or stu.get("section") != section.strip().upper()):
            continue
        if status and r.get("status") != status:
            continue
        ist_date = _to_ist_str(r.get("timestamp"))[:10]
        if start_date and ist_date < start_date:
            continue
        if end_date and ist_date > end_date:
            continue
        filtered_records.append(r)

    daily: Dict[str, Dict[str, int]] = defaultdict(lambda: {"present": 0, "pending": 0, "failed": 0, "total": 0})
    weekly: Dict[str, Dict[str, int]] = defaultdict(lambda: {"present": 0, "total": 0})
    monthly: Dict[str, Dict[str, int]] = defaultdict(lambda: {"present": 0, "total": 0})
    by_branch: Dict[str, Dict[str, int]] = defaultdict(lambda: {"present": 0, "total": 0})
    by_year: Dict[str, Dict[str, int]] = defaultdict(lambda: {"present": 0, "total": 0})
    by_section: Dict[str, Dict[str, int]] = defaultdict(lambda: {"present": 0, "total": 0})
    by_building: Dict[str, Dict[str, int]] = defaultdict(lambda: {"present": 0, "total": 0})
    by_session: Dict[str, Dict[str, Any]] = {}
    student_stats: Dict[str, Dict[str, Any]] = {}

    for r in filtered_records:
        ts = r.get("timestamp")
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=timezone.utc)
        ist_dt = ts.astimezone(IST)
        day_key = ist_dt.strftime("%Y-%m-%d")
        week_key = f"{ist_dt.isocalendar().year}-W{ist_dt.isocalendar().week:02d}"
        month_key = ist_dt.strftime("%Y-%m")
        is_present = r["status"] in (AttendanceStatus.PRESENT.value, AttendanceStatus.EXCUSED.value)

        daily[day_key]["total"] += 1
        if is_present:
            daily[day_key]["present"] += 1
        elif r["status"] == AttendanceStatus.PENDING.value:
            daily[day_key]["pending"] += 1
        elif r["status"] == AttendanceStatus.FAILED.value:
            daily[day_key]["failed"] += 1

        weekly[week_key]["total"] += 1
        monthly[month_key]["total"] += 1
        if is_present:
            weekly[week_key]["present"] += 1
            monthly[month_key]["present"] += 1

        stu = student_by_id.get(r["student_id"], {})
        b_key = stu.get("branch", "Unknown")
        y_key = stu.get("academic_year", "Unknown")
        sec_key = f"{b_key}-{y_key}-{stu.get('section', '?')}"
        bld_key = r.get("building_name", "Unknown")

        for bucket, key in ((by_branch, b_key), (by_year, y_key), (by_section, sec_key), (by_building, bld_key)):
            bucket[key]["total"] += 1
            if is_present:
                bucket[key]["present"] += 1

        sid = r["session_id"]
        if sid not in by_session:
            by_session[sid] = {
                "session_id": sid,
                "session_code": r["session_code"],
                "session_title": r["session_title"],
                "present": 0,
                "total": 0,
            }
        by_session[sid]["total"] += 1
        if is_present:
            by_session[sid]["present"] += 1

        st_id = r["student_id"]
        if st_id not in student_stats:
            student_stats[st_id] = {
                "roll_number": r["roll_number"],
                "student_name": r["student_name"],
                "branch": b_key,
                "academic_year": y_key,
                "section": stu.get("section", "—"),
                "present": 0,
                "total": 0,
            }
        student_stats[st_id]["total"] += 1
        if is_present:
            student_stats[st_id]["present"] += 1

    suspicious = await db["suspicious_events"].find({}).to_list(length=5000)
    suspicious_trends: Dict[str, int] = defaultdict(int)
    for ev in suspicious:
        day = _to_ist_str(ev.get("timestamp"))[:10]
        if start_date and day < start_date:
            continue
        if end_date and day > end_date:
            continue
        suspicious_trends[day] += 1

    def _to_series(d: Dict[str, Dict[str, int]]) -> List[Dict[str, Any]]:
        out = []
        for k in sorted(d.keys()):
            tot = d[k]["total"]
            pres = d[k]["present"]
            out.append(
                {
                    "label": k,
                    "present": pres,
                    "total": tot,
                    "percentage": round((pres / tot) * 100.0, 1) if tot > 0 else 0.0,
                    **{kk: vv for kk, vv in d[k].items() if kk not in ("present", "total")},
                }
            )
        return out

    low_attendance = []
    for st in student_stats.values():
        pct = round((st["present"] / st["total"]) * 100.0, 1) if st["total"] > 0 else 0.0
        if pct < 75.0:
            low_attendance.append({**st, "percentage": pct})
    low_attendance.sort(key=lambda x: x["percentage"])

    return {
        "total_records": len(filtered_records),
        "daily": _to_series(daily),
        "weekly": _to_series(weekly),
        "monthly": _to_series(monthly),
        "by_branch": _to_series(by_branch),
        "by_year": _to_series(by_year),
        "by_section": _to_series(by_section),
        "by_building": _to_series(by_building),
        "by_session": [
            {
                **v,
                "percentage": round((v["present"] / v["total"]) * 100.0, 1) if v["total"] > 0 else 0.0,
            }
            for v in by_session.values()
        ],
        "low_attendance_students": low_attendance[:50],
        "suspicious_trends": [{"label": k, "count": suspicious_trends[k]} for k in sorted(suspicious_trends.keys())],
    }


@router.get("/dashboard/analytics")
async def get_attendance_analytics(
    start_date: Optional[str] = Query(default=None),
    end_date: Optional[str] = Query(default=None),
    branch: Optional[str] = Query(default=None),
    academic_year: Optional[str] = Query(default=None),
    section: Optional[str] = Query(default=None),
    building_id: Optional[str] = Query(default=None),
    session_id: Optional[str] = Query(default=None),
    status: Optional[str] = Query(default=None),
    db: AsyncIOMotorDatabase = Depends(get_db),
    _actor: dict = Depends(require_roles(UserRole.HOD, UserRole.ADMIN)),
) -> Dict[str, Any]:
    """Compute real attendance analytics across dates, branches, years, sections, and buildings."""
    return await _compute_analytics(
        db,
        start_date=start_date,
        end_date=end_date,
        branch=branch,
        academic_year=academic_year,
        section=section,
        building_id=building_id,
        session_id=session_id,
        status=status,
    )


# ---------------------------------------------------------------------------
# 13 Reports & Exports (CSV / Excel)
# ---------------------------------------------------------------------------


@router.get("/dashboard/reports/export")
async def export_report(
    report_type: str = Query(
        default="session",
        pattern="^(daily|session|weekly|monthly|student|missing|suspicious|branch|section|building)$",
    ),
    format: str = Query(default="csv", pattern="^(csv|xlsx)$"),
    session_id: Optional[str] = Query(default=None),
    branch: Optional[str] = Query(default=None),
    academic_year: Optional[str] = Query(default=None),
    section: Optional[str] = Query(default=None),
    start_date: Optional[str] = Query(default=None),
    end_date: Optional[str] = Query(default=None),
    db: AsyncIOMotorDatabase = Depends(get_db),
    actor: dict = Depends(require_roles(UserRole.HOD, UserRole.ADMIN)),
) -> StreamingResponse:
    """Export real MongoDB reports in CSV or Excel (.xlsx) format."""
    headers: List[str] = []
    rows_data: List[List[Any]] = []

    if report_type == "missing":
        missing = await _compute_missing_students(
            db,
            session_id=session_id,
            date_str=start_date,
            branch=branch,
            academic_year=academic_year,
            section=section,
            include_provisional=False,
        )
        headers = [
            "Session Code",
            "Session Title",
            "Roll Number",
            "Student Name",
            "Branch",
            "Academic Year",
            "Section",
            "Status",
            "Last Attempt (IST)",
            "Failure Reason",
        ]
        for r in missing["rows"]:
            rows_data.append(
                [
                    r["session_code"],
                    r["session_title"],
                    r["roll_number"],
                    r["full_name"],
                    r["branch"],
                    r["academic_year"],
                    r["section"],
                    r["attendance_status"],
                    _to_ist_str(r.get("last_attempt_time")),
                    r.get("failure_reason") or "",
                ]
            )
    elif report_type == "suspicious":
        events = await db["suspicious_events"].find({}).sort("timestamp", -1).to_list(length=5000)
        headers = [
            "Session Code",
            "Roll Number",
            "Student Name",
            "Building",
            "Latitude",
            "Longitude",
            "GPS Accuracy (m)",
            "Risk Score",
            "Review Status",
            "Signals",
            "Timestamp (IST)",
        ]
        for e in events:
            rows_data.append(
                [
                    e["session_code"],
                    e["roll_number"],
                    e["student_name"],
                    e["building_name"],
                    e["lat"],
                    e["lng"],
                    e.get("accuracy_meters") or "",
                    e.get("risk_score", 0),
                    e["review_status"],
                    "; ".join(e.get("signals", [])),
                    _to_ist_str(e.get("timestamp")),
                ]
            )
    else:
        analytics = await _compute_analytics(
            db,
            start_date=start_date,
            end_date=end_date,
            branch=branch,
            academic_year=academic_year,
            section=section,
            session_id=session_id,
        )
        if report_type in ("daily", "weekly", "monthly", "branch", "section", "building"):
            key_map = {
                "daily": "daily",
                "weekly": "weekly",
                "monthly": "monthly",
                "branch": "by_branch",
                "section": "by_section",
                "building": "by_building",
            }
            headers = ["Group", "Present", "Total", "Attendance %"]
            for item in analytics[key_map[report_type]]:
                rows_data.append([item["label"], item["present"], item["total"], item["percentage"]])
        elif report_type == "session":
            headers = ["Session Code", "Session Title", "Present", "Total", "Attendance %"]
            for item in analytics["by_session"]:
                rows_data.append(
                    [item["session_code"], item["session_title"], item["present"], item["total"], item["percentage"]]
                )
        else:
            # Individual student attendance records
            records = await db["attendance_records"].find({}).sort("timestamp", -1).to_list(length=5000)
            headers = [
                "Roll Number",
                "Student Name",
                "Session Code",
                "Session Title",
                "Building",
                "Status",
                "Risk Score",
                "Timestamp (IST)",
            ]
            for r in records:
                rows_data.append(
                    [
                        r["roll_number"],
                        r["student_name"],
                        r["session_code"],
                        r["session_title"],
                        r["building_name"],
                        r["status"],
                        r.get("risk_score", 0),
                        _to_ist_str(r.get("timestamp")),
                    ]
                )

    await record_audit_log(
        db,
        action="REPORT_EXPORTED",
        resource_type="report",
        resource_id=report_type,
        actor=actor,
        details={"format": format, "rows": len(rows_data)},
    )

    filename = f"bvrit_{report_type}_report.{format}"
    if format == "csv":
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(headers)
        writer.writerows(rows_data)
        buf.seek(0)
        return StreamingResponse(
            iter([buf.getvalue()]),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    wb = Workbook()
    ws = wb.active
    ws.title = report_type.capitalize()
    ws.append(headers)
    for row in rows_data:
        ws.append(row)
    out_bytes = io.BytesIO()
    wb.save(out_bytes)
    out_bytes.seek(0)
    return StreamingResponse(
        out_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# ---------------------------------------------------------------------------
# Audit Logs & System Settings
# ---------------------------------------------------------------------------


@router.get("/dashboard/audit-logs")
async def list_audit_logs(
    action: Optional[str] = Query(default=None),
    resource_type: Optional[str] = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    db: AsyncIOMotorDatabase = Depends(get_db),
    _actor: dict = Depends(require_roles(UserRole.HOD, UserRole.ADMIN)),
) -> List[Dict[str, Any]]:
    """Return immutable audit log entries (HOD/Admin only)."""
    query: dict = {}
    if action:
        query["action"] = action.strip()
    if resource_type:
        query["resource_type"] = resource_type.strip()

    docs = await db["audit_logs"].find(query).sort("created_at", -1).limit(limit).to_list(length=limit)
    return [
        {
            "id": str(d["_id"]),
            "action": d["action"],
            "resource_type": d["resource_type"],
            "resource_id": d.get("resource_id"),
            "actor_email": d.get("actor_email"),
            "actor_role": d.get("actor_role"),
            "details": d.get("details", {}),
            "created_at": d["created_at"],
        }
        for d in docs
    ]


@router.get("/dashboard/settings")
async def get_system_settings(
    _actor: dict = Depends(require_roles(UserRole.HOD, UserRole.ADMIN)),
) -> Dict[str, Any]:
    """Return non-secret system, privacy, and integration readiness configuration."""
    settings = get_settings()
    return {
        "app_name": settings.APP_NAME,
        "environment": settings.APP_ENV,
        "display_timezone": settings.DISPLAY_TIMEZONE,
        "email_otp_provider": settings.EMAIL_PROVIDER,
        "otp_expiry_minutes": getattr(settings, "OTP_EXPIRE_MINUTES", 10),
        "gps_target_accuracy_meters": settings.DEFAULT_GPS_ACCURACY_THRESHOLD_METERS,
        "gps_max_acceptable_accuracy_meters": settings.MAX_ACCEPTABLE_GPS_ACCURACY_METERS,
        "biometric_policy": {
            "provider": settings.FACE_VERIFICATION_PROVIDER,
            "match_threshold": settings.FACE_MATCH_THRESHOLD,
            "requires_explicit_consent": True,
            "manual_alternative_enabled": True,
            "raw_selfie_retention": "Disabled by default (no indefinite raw selfie storage)",
        },
        "vedic_dev_integration": {
            "status": "Independent (v1)",
            "policy": "No scraping, no credential bypass, modular API adapter reserved for future authorized integration.",
        },
        "indoor_proximity": {
            "status": "Extensible Stub",
            "note": "BLE beacon and managed Wi-Fi BSSID metadata supported per seminar hall; requires campus hardware deployment.",
        },
    }
