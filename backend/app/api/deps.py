"""FastAPI dependencies for authentication, role-based access control, and DB access."""

import asyncio
from typing import Callable
from bson import ObjectId
from fastapi import Depends, Request
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.security import decode_access_token
from app.db.mongodb import connect_to_mongo, db_manager
from app.db.seed import seed_initial_data
from app.models.user import UserRole

_init_lock = asyncio.Lock()


async def get_db() -> AsyncIOMotorDatabase:
    if db_manager.db is None:
        async with _init_lock:
            if db_manager.db is None:
                db = await connect_to_mongo()
                await seed_initial_data(db)
    return db_manager.db


async def get_current_user(
    request: Request,
    db: AsyncIOMotorDatabase = Depends(get_db),
) -> dict:
    """Resolve the authenticated user from HTTP-only cookie or Authorization Bearer token."""
    settings = get_settings()
    token = request.cookies.get(settings.COOKIE_NAME)

    if not token:
        auth_header = request.headers.get("Authorization", "")
        if auth_header.lower().startswith("bearer "):
            token = auth_header[7:].strip()

    if not token:
        raise AppError(401, "NOT_AUTHENTICATED", "Authentication required.")

    payload = decode_access_token(token)
    if not payload or "sub" not in payload:
        raise AppError(401, "INVALID_SESSION", "Session is invalid or expired.")

    user_id = payload["sub"]
    try:
        oid = ObjectId(user_id)
    except Exception:
        raise AppError(401, "INVALID_SESSION", "Invalid user identifier in session.")

    if payload.get("role") == UserRole.STUDENT.value:
        student = await db["students"].find_one({"_id": oid})
        if not student or student.get("enrollment_status") != "Active":
            raise AppError(401, "USER_INACTIVE", "Student account not found or inactive.")
        return {
            "_id": student["_id"],
            "email": student["college_email"],
            "full_name": student["full_name"],
            "role": UserRole.STUDENT.value,
            "branch": student.get("branch"),
            "roll_number": student["roll_number"],
            "is_active": True,
            "created_at": student["created_at"],
            "student_doc": student,
        }

    user = await db["users"].find_one({"_id": oid})
    if not user or not user.get("is_active", False):
        raise AppError(401, "USER_INACTIVE", "Account not found or inactive.")

    return user


def require_roles(*allowed_roles: UserRole) -> Callable:
    """Dependency factory enforcing backend RBAC."""
    allowed_values = {r.value for r in allowed_roles}

    async def _role_guard(current_user: dict = Depends(get_current_user)) -> dict:
        if current_user.get("role") not in allowed_values:
            raise AppError(
                403,
                "FORBIDDEN",
                "You do not have permission to access this resource.",
            )
        return current_user

    return _role_guard
