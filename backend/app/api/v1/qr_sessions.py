"""Dynamic signed QR challenge generation, fresh GPS validation, random checkpoints, and BLE beacon registry."""

from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import json
import secrets
from typing import Any, Dict, List, Optional

from bson import ObjectId
from fastapi import APIRouter, Depends, Query
from motor.motor_asyncio import AsyncIOMotorDatabase
from pydantic import BaseModel, Field

from app.api.deps import get_db, require_roles
from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.rate_limit import SlidingWindowRateLimiter
from app.models.attendance import AttendanceStatus, SessionStatus
from app.models.student import EnrollmentStatus
from app.models.user import UserRole
from app.services.anomaly_engine import evaluate_attendance_anomalies
from app.services.audit_service import record_audit_log
from app.services.biometric_adapter import evaluate_biometric_verification
from app.services.geometry import point_in_polygon
from app.services.realtime import live_broadcaster

router = APIRouter(tags=["qr-and-proximity"])
qr_scan_limiter = SlidingWindowRateLimiter(max_requests=20, window_seconds=60)


class QrChallengeCreate(BaseModel):
    checkpoint_type: str = Field(default="initial", pattern="^(initial|checkpoint)$")
    expiry_seconds: int = Field(default=10, ge=5, le=120)


class FaceLocationVerifyRequest(BaseModel):
    lat: float = Field(..., ge=-90.0, le=90.0)
    lng: float = Field(..., ge=-180.0, le=180.0)
    accuracy_meters: Optional[float] = Field(default=None, ge=0.0, le=500000.0)
    device_location_timestamp: Optional[datetime] = None
    location_age_seconds: Optional[float] = Field(default=None, ge=0.0)
    device_fingerprint: Optional[str] = Field(default=None, max_length=128)
    biometric_consent_given: bool = False
    live_photo_captured: bool = False
    blink_detected: bool = False


class QrScanSubmitRequest(BaseModel):
    qr_token: str = Field(..., min_length=10)
    verification_ticket_id: Optional[str] = Field(default=None, max_length=64)
    lat: float = Field(..., ge=-90.0, le=90.0)
    lng: float = Field(..., ge=-180.0, le=180.0)
    accuracy_meters: Optional[float] = Field(default=None, ge=0.0, le=500000.0)
    device_location_timestamp: Optional[datetime] = None
    location_age_seconds: Optional[float] = Field(default=None, ge=0.0)
    device_fingerprint: Optional[str] = Field(default=None, max_length=128)
    stage: str = Field(default="submit", pattern="^(preflight|submit)$")
    biometric_consent_given: bool = False
    live_photo_captured: bool = False
    blink_detected: bool = False


class BleBeaconCreate(BaseModel):
    beacon_id: str = Field(..., min_length=3, max_length=64)
    building_id: str
    seminar_hall_id: str
    enabled: bool = False
    hardware_metadata: Dict[str, Any] = Field(default_factory=dict)


def _sign_qr_payload(payload: Dict[str, Any]) -> str:
    settings = get_settings()
    body = json.dumps(payload, separators=(",", ":"), sort_keys=True)
    sig = hmac.new(settings.JWT_SECRET_KEY.encode("utf-8"), body.encode("utf-8"), hashlib.sha256).hexdigest()
    return json.dumps({"p": payload, "s": sig}, separators=(",", ":"))


def _verify_qr_token(qr_token: str) -> Dict[str, Any]:
    settings = get_settings()
    try:
        parsed = json.loads(qr_token)
        payload = parsed["p"]
        sig = parsed["s"]
    except Exception:
        raise AppError(400, "INVALID_QR_FORMAT", "QR payload format is invalid.")

    body = json.dumps(payload, separators=(",", ":"), sort_keys=True)
    expected_sig = hmac.new(
        settings.JWT_SECRET_KEY.encode("utf-8"), body.encode("utf-8"), hashlib.sha256
    ).hexdigest()
    if not hmac.compare_digest(sig, expected_sig):
        raise AppError(401, "INVALID_QR_SIGNATURE", "QR signature verification failed.")

    now_ts = int(datetime.now(timezone.utc).timestamp())
    if now_ts > int(payload.get("exp", 0)):
        raise AppError(409, "QR_EXPIRED", "QR challenge has expired. Scan the latest screen QR.")
    return payload


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _is_student_eligible(student: dict, session: dict) -> bool:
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


@router.post("/sessions/{session_id}/qr-challenge")
async def create_qr_challenge(
    session_id: str,
    payload: QrChallengeCreate,
    db: AsyncIOMotorDatabase = Depends(get_db),
    actor: dict = Depends(require_roles(UserRole.HOD, UserRole.ADMIN)),
) -> Dict[str, Any]:
    """Generate a short-lived cryptographically signed QR challenge for an active CRT session."""
    try:
        oid = ObjectId(session_id)
    except Exception:
        raise AppError(400, "INVALID_SESSION_ID", "Invalid session_id.")

    session = await db["attendance_sessions"].find_one({"_id": oid})
    if not session:
        raise AppError(404, "SESSION_NOT_FOUND", "Attendance session not found.")
    if session.get("status") != SessionStatus.ACTIVE.value:
        raise AppError(409, "SESSION_NOT_ACTIVE", "QR challenges can only be generated for Active sessions.")

    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(seconds=payload.expiry_seconds)
    challenge_id = secrets.token_urlsafe(12)

    qr_payload = {
        "cid": challenge_id,
        "sid": session_id,
        "bid": session["building_id"],
        "hid": session.get("seminar_hall_id"),
        "typ": payload.checkpoint_type,
        "iat": int(now.timestamp()),
        "exp": int(expires_at.timestamp()),
    }
    qr_token = _sign_qr_payload(qr_payload)

    await db["qr_challenges"].insert_one(
        {
            "challenge_id": challenge_id,
            "session_id": session_id,
            "building_id": session["building_id"],
            "seminar_hall_id": session.get("seminar_hall_id"),
            "checkpoint_type": payload.checkpoint_type,
            "expiry_seconds": payload.expiry_seconds,
            "created_at": now,
            "expires_at": expires_at,
        }
    )

    await record_audit_log(
        db,
        action="QR_CHALLENGE_GENERATED",
        resource_type="attendance_session",
        resource_id=session_id,
        actor=actor,
        details={"challenge_id": challenge_id, "checkpoint_type": payload.checkpoint_type, "expiry_seconds": payload.expiry_seconds},
    )

    return {
        "challenge_id": challenge_id,
        "session_id": session_id,
        "checkpoint_type": payload.checkpoint_type,
        "expiry_seconds": payload.expiry_seconds,
        "expires_at": expires_at.isoformat(),
        "qr_token": qr_token,
    }


@router.post("/student/sessions/{session_id}/verify-face-and-unlock-qr")
async def verify_face_location_and_unlock_qr(
    session_id: str,
    payload: FaceLocationVerifyRequest,
    db: AsyncIOMotorDatabase = Depends(get_db),
    current_user: dict = Depends(require_roles(UserRole.STUDENT)),
) -> Dict[str, Any]:
    """
    Step 1 of Attendance: Validate fresh GPS against the session's building geofence,
    then verify blink-captured face/liveness and issue a 5-minute QR scan unlock ticket.
    """
    settings = get_settings()
    student = current_user["student_doc"]
    sid = str(student["_id"])
    now = datetime.now(timezone.utc)

    try:
        sess_oid = ObjectId(session_id)
    except Exception:
        raise AppError(400, "INVALID_SESSION_ID", "Invalid session_id.")

    session = await db["attendance_sessions"].find_one({"_id": sess_oid})
    if not session:
        raise AppError(404, "SESSION_NOT_FOUND", "Attendance session not found.")
    if session.get("status") != SessionStatus.ACTIVE.value:
        raise AppError(409, "SESSION_NOT_ACTIVE", "Attendance session is not active.")
    if not _is_student_eligible(student, session):
        raise AppError(403, "NOT_ELIGIBLE", "You are not eligible for this session.")

    if payload.location_age_seconds is not None and payload.location_age_seconds > 45:
        return {
            "unlocked": False,
            "decision": "Technical failure",
            "message": "Location reading is stale. Please capture a fresh GPS reading and retry.",
        }

    if (
        payload.accuracy_meters is not None
        and payload.accuracy_meters > settings.MAX_ACCEPTABLE_GPS_ACCURACY_METERS
    ):
        return {
            "unlocked": False,
            "decision": "Technical failure",
            "measured_accuracy_meters": payload.accuracy_meters,
            "message": f"GPS accuracy is poor (±{round(payload.accuracy_meters)}m). Move near a window or retry location.",
        }

    building = await db["buildings"].find_one({"_id": ObjectId(session["building_id"])})
    if not building:
        raise AppError(500, "BUILDING_MISSING", "Authorized building configuration missing.")

    inside_geofence = point_in_polygon(payload.lat, payload.lng, building["coordinates"])
    if not inside_geofence:
        await db["verification_attempts"].insert_one(
            {
                "session_id": session_id,
                "student_id": sid,
                "roll_number": student["roll_number"],
                "building_id": session["building_id"],
                "lat": payload.lat,
                "lng": payload.lng,
                "accuracy_meters": payload.accuracy_meters,
                "inside_geofence": False,
                "outcome": AttendanceStatus.FAILED.value,
                "signals": ["Location outside authorized building geofence during face verification"],
                "timestamp": now,
            }
        )
        return {
            "unlocked": False,
            "decision": "Rejected",
            "building_name": building["name"],
            "message": f"Location is outside {building['name']} geofence. Move inside the building to verify face.",
        }

    if not payload.live_photo_captured or not payload.blink_detected:
        return {
            "unlocked": False,
            "gps_verified": True,
            "requires_blink_camera": True,
            "building_name": building["name"],
            "decision": "Pending",
            "message": f"Location inside {building['name']} verified. Opening blink-to-capture camera.",
        }

    bio = evaluate_biometric_verification(
        face_enrollment_status=student.get("face_enrollment_status", "Not enrolled"),
        has_enrolled_photo=bool(student.get("photograph_ref")),
        biometric_consent_given=payload.biometric_consent_given,
        require_biometric=session.get("require_biometric", False),
        live_photo_captured=payload.live_photo_captured,
        blink_detected=payload.blink_detected,
    )

    if session.get("require_biometric", False) and not bio.verified:
        return {
            "unlocked": False,
            "decision": "Face enrollment pending" if bio.status == "enrollment_pending" else "Requires HOD review",
            "biometric_status": bio.status,
            "message": bio.message,
        }

    ticket_id = secrets.token_urlsafe(16)
    expires_at = now + timedelta(minutes=5)
    await db["face_verification_tickets"].insert_one(
        {
            "ticket_id": ticket_id,
            "student_id": sid,
            "roll_number": student["roll_number"],
            "session_id": session_id,
            "building_id": session["building_id"],
            "biometric_status": bio.status,
            "blink_detected": payload.blink_detected,
            "lat": payload.lat,
            "lng": payload.lng,
            "used": False,
            "created_at": now,
            "expires_at": expires_at,
        }
    )

    return {
        "unlocked": True,
        "decision": "Verified",
        "verification_ticket_id": ticket_id,
        "expires_in_seconds": 300,
        "unlock_expires_at": expires_at.isoformat(),
        "building_name": building["name"],
        "biometric_status": bio.status,
        "message": f"Face & {building['name']} location verified. Scan classroom QR within 5 minutes.",
    }


@router.post("/student/qr/validate-and-mark")
async def validate_qr_and_mark_attendance(
    payload: QrScanSubmitRequest,
    db: AsyncIOMotorDatabase = Depends(get_db),
    current_user: dict = Depends(require_roles(UserRole.STUDENT)),
) -> Dict[str, Any]:
    """
    Validate signed QR challenge + fresh GPS reading against building geofence,
    then either authorize opening the blink-to-capture camera (preflight) or record
    initial attendance / random checkpoint.
    """
    settings = get_settings()
    student = current_user["student_doc"]
    sid = str(student["_id"])
    now = datetime.now(timezone.utc)

    allowed, retry_after = qr_scan_limiter.check_and_record(f"qr:{sid}")
    if not allowed:
        raise AppError(429, "RATE_LIMITED", f"Too many QR scan attempts. Retry in {retry_after}s.")

    qr_data = _verify_qr_token(payload.qr_token)
    challenge_id = qr_data["cid"]
    session_id = qr_data["sid"]
    checkpoint_type = qr_data.get("typ", "initial")

    # Verify challenge exists in DB and matches session/building
    chal_doc = await db["qr_challenges"].find_one({"challenge_id": challenge_id})
    if not chal_doc or chal_doc["session_id"] != session_id:
        raise AppError(404, "QR_CHALLENGE_NOT_FOUND", "QR challenge is unrecognized or invalidated.")

    session = await db["attendance_sessions"].find_one({"_id": ObjectId(session_id)})
    if not session:
        raise AppError(404, "SESSION_NOT_FOUND", "Attendance session not found.")
    if session.get("status") != SessionStatus.ACTIVE.value:
        raise AppError(409, "SESSION_NOT_ACTIVE", "Attendance session is not active.")
    if not _is_student_eligible(student, session):
        raise AppError(403, "NOT_ELIGIBLE", "You are not eligible for this session.")

    # Prevent reuse of the same challenge by the same student
    already_used = await db["qr_checkpoint_records"].find_one(
        {"student_id": sid, "challenge_id": challenge_id}
    )
    if already_used:
        raise AppError(409, "QR_CHALLENGE_REUSED", "You have already used this QR challenge.")

    # Fresh GPS check: prefer same-device location_age_seconds (avoids phone vs server clock skew),
    # falling back to device_location_timestamp comparison when age is not provided.
    if payload.location_age_seconds is not None:
        if payload.location_age_seconds > 45:
            return {
                "decision": "Technical failure",
                "gps_verified": False,
                "requires_blink_camera": False,
                "message": "Location reading is stale. Please capture a fresh GPS reading and retry.",
            }
    elif payload.device_location_timestamp is not None:
        loc_ts = _ensure_utc(payload.device_location_timestamp)
        if abs((now - loc_ts).total_seconds()) > 45:
            return {
                "decision": "Technical failure",
                "gps_verified": False,
                "requires_blink_camera": False,
                "message": "Location reading is stale. Please capture a fresh GPS reading and retry.",
            }

    # Poor GPS accuracy -> ask for retry without accusing student
    if (
        payload.accuracy_meters is not None
        and payload.accuracy_meters > settings.MAX_ACCEPTABLE_GPS_ACCURACY_METERS
    ):
        return {
            "decision": "Technical failure",
            "gps_verified": False,
            "requires_blink_camera": False,
            "measured_accuracy_meters": payload.accuracy_meters,
            "message": f"GPS accuracy is poor (±{round(payload.accuracy_meters)}m). Move near a window or retry location.",
        }

    building = await db["buildings"].find_one({"_id": ObjectId(session["building_id"])})
    if not building:
        raise AppError(500, "BUILDING_MISSING", "Authorized building configuration missing.")

    inside_geofence = point_in_polygon(payload.lat, payload.lng, building["coordinates"])
    if not inside_geofence:
        await db["verification_attempts"].insert_one(
            {
                "session_id": session_id,
                "student_id": sid,
                "roll_number": student["roll_number"],
                "building_id": session["building_id"],
                "challenge_id": challenge_id,
                "lat": payload.lat,
                "lng": payload.lng,
                "accuracy_meters": payload.accuracy_meters,
                "inside_geofence": False,
                "outcome": AttendanceStatus.FAILED.value,
                "signals": ["Location outside authorized building geofence"],
                "timestamp": now,
            }
        )
        return {
            "decision": "Rejected",
            "gps_verified": False,
            "requires_blink_camera": False,
            "building_name": building["name"],
            "message": f"Location is outside {building['name']} geofence. Move inside the building and retry.",
        }

    # Preflight step: QR + GPS verified -> tell frontend to open blink-to-capture camera (for initial)
    if payload.stage == "preflight" and checkpoint_type == "initial":
        return {
            "decision": "Pending",
            "gps_verified": True,
            "requires_blink_camera": True,
            "building_name": building["name"],
            "location_note": "Building-level GPS verified (note: GPS cannot distinguish specific indoor rooms).",
            "message": "QR & building GPS verified. Opening front camera for blink-to-capture.",
        }

    # For initial check-in, enforce valid 5-minute Face+Location verification ticket
    ticket_doc = None
    if checkpoint_type == "initial":
        if not payload.verification_ticket_id:
            raise AppError(
                403,
                "FACE_VERIFICATION_REQUIRED",
                "Complete location and blink-to-capture face verification before scanning QR.",
            )
        ticket_doc = await db["face_verification_tickets"].find_one(
            {
                "ticket_id": payload.verification_ticket_id,
                "student_id": sid,
                "session_id": session_id,
            }
        )
        if not ticket_doc:
            raise AppError(
                403,
                "FACE_VERIFICATION_REQUIRED",
                "Face & location verification ticket not found for this session.",
            )
        if ticket_doc.get("used"):
            raise AppError(
                409,
                "VERIFICATION_TICKET_USED",
                "This verification ticket was already used.",
            )
        if now > _ensure_utc(ticket_doc["expires_at"]):
            raise AppError(
                409,
                "VERIFICATION_WINDOW_EXPIRED",
                "Your 5-minute face verification window expired. Re-verify face & location.",
            )

    # Record checkpoint scan
    if checkpoint_type == "checkpoint":
        await db["qr_checkpoint_records"].insert_one(
            {
                "student_id": sid,
                "roll_number": student["roll_number"],
                "session_id": session_id,
                "challenge_id": challenge_id,
                "checkpoint_type": "checkpoint",
                "lat": payload.lat,
                "lng": payload.lng,
                "accuracy_meters": payload.accuracy_meters,
                "timestamp": now,
            }
        )
        total_checkpoints = await db["qr_checkpoint_records"].count_documents(
            {"student_id": sid, "session_id": session_id}
        )
        await db["attendance_records"].update_one(
            {"student_id": sid, "session_id": session_id},
            {"$set": {"checkpoint_count": total_checkpoints, "last_checkpoint_at": now}},
        )
        await live_broadcaster.broadcast_event(
            "qr_checkpoint",
            {
                "session_id": session_id,
                "roll_number": student["roll_number"],
                "checkpoint_count": total_checkpoints,
                "timestamp": now.isoformat(),
            },
        )
        return {
            "decision": "Accepted",
            "gps_verified": True,
            "requires_blink_camera": False,
            "checkpoint_count": total_checkpoints,
            "message": f"Random checkpoint #{total_checkpoints} recorded at {building['name']}.",
        }

    # Initial check-in submission
    existing_rec = await db["attendance_records"].find_one({"student_id": sid, "session_id": session_id})
    if existing_rec and existing_rec.get("status") == AttendanceStatus.PRESENT.value:
        raise AppError(409, "DUPLICATE_ATTENDANCE", "Initial attendance has already been accepted for this session.")

    bio = evaluate_biometric_verification(
        face_enrollment_status=student.get("face_enrollment_status", "Not enrolled"),
        has_enrolled_photo=bool(student.get("photograph_ref")),
        biometric_consent_given=payload.biometric_consent_given,
        require_biometric=session.get("require_biometric", False),
        live_photo_captured=payload.live_photo_captured,
        blink_detected=payload.blink_detected,
    )

    device_reused = False
    if payload.device_fingerprint:
        other_dev = await db["verification_attempts"].find_one(
            {"session_id": session_id, "device_fingerprint": payload.device_fingerprint, "student_id": {"$ne": sid}}
        )
        device_reused = other_dev is not None

    anomaly = evaluate_attendance_anomalies(
        inside_geofence=True,
        accuracy_meters=payload.accuracy_meters,
        max_accuracy_threshold=settings.MAX_ACCEPTABLE_GPS_ACCURACY_METERS,
        target_accuracy_threshold=settings.DEFAULT_GPS_ACCURACY_THRESHOLD_METERS,
        device_reused_by_other_student=device_reused,
        recent_failed_attempts=0,
        biometric_failed=session.get("require_biometric", False) and not bio.verified,
    )

    if bio.status == "enrollment_pending" and session.get("require_biometric", False):
        decision = "Face enrollment pending"
        att_status = AttendanceStatus.PENDING.value
        msg = bio.message
    elif session.get("require_biometric", False) and not bio.verified:
        decision = "Requires HOD review"
        att_status = AttendanceStatus.PENDING.value
        msg = bio.message
    elif device_reused:
        decision = "Requires HOD review"
        att_status = AttendanceStatus.PENDING.value
        msg = "Submitted for HOD review due to shared device signal."
    else:
        decision = "Accepted"
        att_status = AttendanceStatus.PRESENT.value
        msg = f"Initial QR + GPS check-in accepted for {building['name']}."

    await db["qr_checkpoint_records"].insert_one(
        {
            "student_id": sid,
            "roll_number": student["roll_number"],
            "session_id": session_id,
            "challenge_id": challenge_id,
            "checkpoint_type": "initial",
            "lat": payload.lat,
            "lng": payload.lng,
            "accuracy_meters": payload.accuracy_meters,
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
        "status": att_status,
        "decision": decision,
        "checkpoint_count": 1,
        "lat": payload.lat,
        "lng": payload.lng,
        "accuracy_meters": payload.accuracy_meters,
        "inside_geofence": True,
        "biometric_status": bio.status,
        "blink_detected": payload.blink_detected,
        "risk_score": anomaly.risk_score,
        "signals": anomaly.signals,
        "message": msg,
        "timestamp": now,
    }

    if existing_rec:
        await db["attendance_records"].update_one({"_id": existing_rec["_id"]}, {"$set": rec_fields})
    else:
        await db["attendance_records"].insert_one(rec_fields)

    if ticket_doc is not None:
        await db["face_verification_tickets"].update_one(
            {"_id": ticket_doc["_id"]},
            {"$set": {"used": True, "used_at": now}},
        )

    await live_broadcaster.broadcast_event(
        "attendance_attempt",
        {
            "session_id": session_id,
            "session_code": session["session_code"],
            "roll_number": student["roll_number"],
            "student_name": student["full_name"],
            "building_name": building["name"],
            "status": att_status,
            "timestamp": now.isoformat(),
        },
    )

    return {
        "decision": decision,
        "status": att_status,
        "gps_verified": True,
        "biometric_status": bio.status,
        "checkpoint_count": 1,
        "building_name": building["name"],
        "message": msg,
        "timestamp_utc": now.isoformat(),
    }


# ---------------------------------------------------------------------------
# Phase H: Configurable Seminar Hall BLE Beacon Registry
# ---------------------------------------------------------------------------


@router.get("/geofences/ble-beacons")
async def list_ble_beacons(
    building_id: Optional[str] = Query(default=None),
    db: AsyncIOMotorDatabase = Depends(get_db),
    _actor: dict = Depends(require_roles(UserRole.HOD, UserRole.ADMIN)),
) -> List[Dict[str, Any]]:
    """List registered seminar hall BLE beacons (hardware deployment required before active verification)."""
    query: dict = {}
    if building_id:
        query["building_id"] = building_id
    docs = await db["ble_beacons"].find(query).to_list(length=200)
    return [
        {
            "id": str(d["_id"]),
            "beacon_id": d["beacon_id"],
            "building_id": d["building_id"],
            "seminar_hall_id": d["seminar_hall_id"],
            "enabled": d.get("enabled", False),
            "hardware_metadata": d.get("hardware_metadata", {}),
            "hardware_note": "BLE proximity is an auxiliary signal; requires physical beacon installation and calibration.",
        }
        for d in docs
    ]


@router.post("/geofences/ble-beacons", status_code=201)
async def register_ble_beacon(
    payload: BleBeaconCreate,
    db: AsyncIOMotorDatabase = Depends(get_db),
    actor: dict = Depends(require_roles(UserRole.HOD, UserRole.ADMIN)),
) -> Dict[str, Any]:
    """Register or update a seminar hall BLE beacon configuration (HOD/Admin only)."""
    now = datetime.now(timezone.utc)
    doc = {
        "beacon_id": payload.beacon_id.strip(),
        "building_id": payload.building_id,
        "seminar_hall_id": payload.seminar_hall_id,
        "enabled": payload.enabled,
        "hardware_metadata": payload.hardware_metadata,
        "updated_at": now,
    }
    res = await db["ble_beacons"].insert_one(doc)
    await record_audit_log(
        db,
        action="BLE_BEACON_REGISTERED",
        resource_type="ble_beacon",
        resource_id=str(res.inserted_id),
        actor=actor,
        details={"beacon_id": doc["beacon_id"], "seminar_hall_id": doc["seminar_hall_id"]},
    )
    return {"id": str(res.inserted_id), **{k: v for k, v in doc.items() if k != "_id"}}
