"""Authentication endpoints for HOD, System Admin, and strict @bvrit.ac.in student OTP login."""

from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import secrets
from fastapi import APIRouter, Depends, Request, Response
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.api.deps import get_current_user, get_db
from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.rate_limit import login_attempt_limiter, otp_request_limiter
from app.core.security import (
    create_access_token,
    validate_bvrit_student_email,
    verify_password,
)
from app.models.user import (
    LoginRequest,
    LoginResponse,
    StudentEmailValidationRequest,
    StudentEmailValidationResponse,
    StudentOtpRequest,
    StudentOtpRequestResponse,
    StudentOtpVerifyRequest,
    UserOut,
    UserRole,
)
from app.services.audit_service import record_audit_log
from app.services.email_adapter import send_student_otp_email

router = APIRouter(prefix="/auth", tags=["auth"])

OTP_EXPIRY_MINUTES = 10
OTP_MAX_VERIFY_ATTEMPTS = 5


def _hash_otp(otp: str, salt: str) -> str:
    return hashlib.sha256(f"{salt}:{otp}".encode("utf-8")).hexdigest()


def _serialize_user(doc: dict) -> UserOut:
    return UserOut(
        id=str(doc["_id"]),
        email=doc["email"],
        full_name=doc["full_name"],
        role=UserRole(doc["role"]),
        branch=doc.get("branch"),
        is_active=doc.get("is_active", True),
        created_at=doc["created_at"],
    )


def _set_session_cookie(response: Response, token: str) -> None:
    settings = get_settings()
    response.set_cookie(
        key=settings.COOKIE_NAME,
        value=token,
        httponly=True,
        secure=settings.COOKIE_SECURE,
        samesite=settings.COOKIE_SAMESITE,
        max_age=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        path="/",
    )


@router.post("/login", response_model=LoginResponse)
async def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: AsyncIOMotorDatabase = Depends(get_db),
) -> LoginResponse:
    """Authenticate provisioned HOD or System Admin accounts."""
    email_normalized = payload.email.strip().lower()
    client_ip = request.client.host if request.client else "unknown"
    allowed, retry_after = login_attempt_limiter.check_and_record(f"login:{client_ip}:{email_normalized}")
    if not allowed:
        raise AppError(
            429,
            "RATE_LIMITED",
            f"Too many login attempts. Try again in {retry_after} seconds.",
        )

    user = await db["users"].find_one({"email": email_normalized})
    if not user or not verify_password(payload.password, user.get("password_hash", "")):
        await record_audit_log(
            db,
            action="AUTH_LOGIN_FAILED",
            resource_type="user",
            details={"email": email_normalized},
        )
        raise AppError(401, "INVALID_CREDENTIALS", "Invalid email or password.")

    if not user.get("is_active", False):
        raise AppError(403, "ACCOUNT_DISABLED", "This account is disabled.")

    token = create_access_token(
        subject=str(user["_id"]),
        role=user["role"],
        extra_claims={"email": user["email"]},
    )
    _set_session_cookie(response, token)

    await record_audit_log(
        db,
        action="AUTH_LOGIN_SUCCESS",
        resource_type="user",
        resource_id=str(user["_id"]),
        actor=user,
    )

    return LoginResponse(access_token=token, user=_serialize_user(user))


@router.post("/logout")
async def logout(response: Response) -> dict:
    """Clear the HTTP-only session cookie."""
    settings = get_settings()
    response.delete_cookie(key=settings.COOKIE_NAME, path="/")
    return {"message": "Logged out."}


@router.get("/me", response_model=UserOut)
async def me(current_user: dict = Depends(get_current_user)) -> UserOut:
    """Return the currently authenticated user's profile."""
    return _serialize_user(current_user)


@router.post("/student/validate-email", response_model=StudentEmailValidationResponse)
async def validate_student_email(
    payload: StudentEmailValidationRequest,
    db: AsyncIOMotorDatabase = Depends(get_db),
) -> StudentEmailValidationResponse:
    """
    Validate a student's official @bvrit.ac.in email format and check student DB registration.
    Does NOT grant access without verified OTP ownership.
    """
    settings = get_settings()
    roll_number = validate_bvrit_student_email(payload.email)

    if not roll_number:
        return StudentEmailValidationResponse(
            valid_format=False,
            roll_number=None,
            domain_allowed=False,
            registered=False,
            message="Only official ROLLNUMBER@bvrit.ac.in addresses are accepted. Personal domains are rejected.",
            email_provider_configured=settings.EMAIL_PROVIDER != "unconfigured",
        )

    student = await db["students"].find_one({"roll_number": roll_number})
    if not student:
        return StudentEmailValidationResponse(
            valid_format=True,
            roll_number=roll_number,
            domain_allowed=True,
            registered=False,
            message=f"Roll number {roll_number} is not registered in the BVRIT student database yet.",
            email_provider_configured=settings.EMAIL_PROVIDER != "unconfigured",
        )

    provider_ready = settings.EMAIL_PROVIDER != "unconfigured"
    msg = (
        "Registered student found. OTP verification ready."
        if provider_ready
        else "Registered student found, but the institutional email OTP provider is not configured yet."
    )
    return StudentEmailValidationResponse(
        valid_format=True,
        roll_number=roll_number,
        domain_allowed=True,
        registered=True,
        message=msg,
        email_provider_configured=provider_ready,
    )


@router.post("/student/login", response_model=LoginResponse)
async def direct_student_login(
    payload: StudentOtpRequest,
    request: Request,
    response: Response,
    db: AsyncIOMotorDatabase = Depends(get_db),
) -> LoginResponse:
    """
    Direct @bvrit.ac.in student login without OTP (when REQUIRE_STUDENT_OTP=false).
    Still enforces domain validation, pre-registered student lookup, active status, and rate limiting.
    """
    settings = get_settings()
    if settings.REQUIRE_STUDENT_OTP:
        raise AppError(403, "OTP_REQUIRED", "OTP verification is required for student login.")

    roll_number = validate_bvrit_student_email(payload.email)
    if not roll_number:
        raise AppError(
            422,
            "INVALID_STUDENT_EMAIL",
            "Only official ROLLNUMBER@bvrit.ac.in addresses are accepted.",
        )

    client_ip = request.client.host if request.client else "unknown"
    allowed, retry_after = login_attempt_limiter.check_and_record(f"stu_login:{client_ip}:{roll_number}")
    if not allowed:
        raise AppError(429, "RATE_LIMITED", f"Too many login attempts. Try again in {retry_after} seconds.")

    student = await db["students"].find_one({"roll_number": roll_number})
    if not student:
        raise AppError(
            403,
            "STUDENT_NOT_REGISTERED",
            f"Roll number {roll_number} is not registered. Public registration is disabled.",
        )
    if student.get("enrollment_status") != "Active":
        raise AppError(403, "STUDENT_INACTIVE", "Student enrollment status is not Active.")

    token = create_access_token(
        subject=str(student["_id"]),
        role=UserRole.STUDENT.value,
        extra_claims={
            "email": student["college_email"],
            "roll_number": roll_number,
            "branch": student["branch"],
        },
    )
    _set_session_cookie(response, token)

    user_out = UserOut(
        id=str(student["_id"]),
        email=student["college_email"],
        full_name=student["full_name"],
        role=UserRole.STUDENT,
        branch=student.get("branch"),
        is_active=True,
        created_at=student["created_at"],
    )
    await record_audit_log(
        db,
        action="STUDENT_DIRECT_LOGIN_SUCCESS",
        resource_type="student",
        resource_id=str(student["_id"]),
        actor={"_id": student["_id"], "email": student["college_email"], "role": UserRole.STUDENT.value},
        details={"roll_number": roll_number},
    )
    return LoginResponse(access_token=token, user=user_out)


@router.post("/student/request-otp", response_model=StudentOtpRequestResponse)
async def request_student_otp(
    payload: StudentOtpRequest,
    request: Request,
    db: AsyncIOMotorDatabase = Depends(get_db),
) -> StudentOtpRequestResponse:
    """
    Issue a short-lived hashed 6-digit OTP to a pre-registered ROLLNUMBER@bvrit.ac.in student.
    Rate-limited and never simulates delivery in production.
    """
    roll_number = validate_bvrit_student_email(payload.email)
    if not roll_number:
        raise AppError(
            422,
            "INVALID_STUDENT_EMAIL",
            "Only official ROLLNUMBER@bvrit.ac.in addresses are accepted.",
        )

    client_ip = request.client.host if request.client else "unknown"
    allowed, retry_after = otp_request_limiter.check_and_record(f"otp:{client_ip}:{roll_number}")
    if not allowed:
        raise AppError(
            429,
            "OTP_RATE_LIMITED",
            f"Too many OTP requests. Try again in {retry_after} seconds.",
        )

    student = await db["students"].find_one({"roll_number": roll_number})
    if not student:
        raise AppError(
            403,
            "STUDENT_NOT_REGISTERED",
            f"Roll number {roll_number} is not registered. Public registration is disabled.",
        )
    if student.get("enrollment_status") != "Active":
        raise AppError(403, "STUDENT_INACTIVE", "Student enrollment status is not Active.")

    otp_code = f"{secrets.randbelow(1_000_000):06d}"
    salt = secrets.token_hex(16)
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(minutes=OTP_EXPIRY_MINUTES)

    send_result = await send_student_otp_email(student["college_email"], roll_number, otp_code)
    if not send_result.sent:
        raise AppError(503, "EMAIL_PROVIDER_UNCONFIGURED", send_result.message)

    await db["otp_challenges"].update_many(
        {"roll_number": roll_number, "used": False},
        {"$set": {"used": True}},
    )
    await db["otp_challenges"].insert_one(
        {
            "roll_number": roll_number,
            "email": student["college_email"],
            "salt": salt,
            "otp_hash": _hash_otp(otp_code, salt),
            "attempts": 0,
            "used": False,
            "created_at": now,
            "expires_at": expires_at,
        }
    )

    await record_audit_log(
        db,
        action="STUDENT_OTP_REQUESTED",
        resource_type="student",
        resource_id=str(student["_id"]),
        details={"roll_number": roll_number, "provider": send_result.provider},
    )

    return StudentOtpRequestResponse(
        sent=True,
        provider=send_result.provider,
        roll_number=roll_number,
        expires_in_seconds=OTP_EXPIRY_MINUTES * 60,
        message=send_result.message,
        dev_otp_preview=send_result.dev_otp_preview,
    )


@router.post("/student/verify-otp", response_model=LoginResponse)
async def verify_student_otp(
    payload: StudentOtpVerifyRequest,
    request: Request,
    response: Response,
    db: AsyncIOMotorDatabase = Depends(get_db),
) -> LoginResponse:
    """Verify student OTP ownership and issue a student-scoped session."""
    roll_number = validate_bvrit_student_email(payload.email)
    if not roll_number:
        raise AppError(422, "INVALID_STUDENT_EMAIL", "Only ROLLNUMBER@bvrit.ac.in is accepted.")

    client_ip = request.client.host if request.client else "unknown"
    allowed, retry_after = login_attempt_limiter.check_and_record(f"otp_verify:{client_ip}:{roll_number}")
    if not allowed:
        raise AppError(429, "RATE_LIMITED", f"Too many attempts. Try again in {retry_after} seconds.")

    challenge = await db["otp_challenges"].find_one(
        {"roll_number": roll_number, "used": False},
        sort=[("created_at", -1)],
    )
    if not challenge:
        raise AppError(401, "OTP_INVALID", "No active verification code found. Request a new code.")

    now = datetime.now(timezone.utc)
    expires_at = challenge["expires_at"]
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if now > expires_at:
        await db["otp_challenges"].update_one({"_id": challenge["_id"]}, {"$set": {"used": True}})
        raise AppError(401, "OTP_EXPIRED", "Verification code has expired. Request a new code.")

    if challenge.get("attempts", 0) >= OTP_MAX_VERIFY_ATTEMPTS:
        await db["otp_challenges"].update_one({"_id": challenge["_id"]}, {"$set": {"used": True}})
        raise AppError(401, "OTP_LOCKED", "Too many incorrect attempts. Request a new code.")

    expected_hash = challenge["otp_hash"]
    actual_hash = _hash_otp(payload.otp.strip(), challenge["salt"])
    if not hmac.compare_digest(actual_hash, expected_hash):
        await db["otp_challenges"].update_one(
            {"_id": challenge["_id"]},
            {"$inc": {"attempts": 1}},
        )
        raise AppError(401, "OTP_INVALID", "Incorrect verification code.")

    await db["otp_challenges"].update_one({"_id": challenge["_id"]}, {"$set": {"used": True}})
    student = await db["students"].find_one({"roll_number": roll_number})
    if not student:
        raise AppError(404, "STUDENT_NOT_FOUND", "Student record not found.")

    token = create_access_token(
        subject=str(student["_id"]),
        role=UserRole.STUDENT.value,
        extra_claims={"email": student["college_email"], "roll_number": roll_number},
    )
    _set_session_cookie(response, token)

    user_out = UserOut(
        id=str(student["_id"]),
        email=student["college_email"],
        full_name=student["full_name"],
        role=UserRole.STUDENT,
        branch=student.get("branch"),
        is_active=True,
        created_at=student["created_at"],
    )

    await record_audit_log(
        db,
        action="STUDENT_LOGIN_SUCCESS",
        resource_type="student",
        resource_id=str(student["_id"]),
        details={"roll_number": roll_number},
    )

    return LoginResponse(access_token=token, user=user_out)
