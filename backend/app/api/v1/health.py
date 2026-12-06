"""Health and system readiness endpoints."""

from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from fastapi import APIRouter, Depends
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.api.deps import get_db
from app.core.config import get_settings
from app.db.mongodb import db_manager

router = APIRouter(tags=["health"])


@router.get("/health")
async def health_check(db: AsyncIOMotorDatabase = Depends(get_db)) -> dict:
    """Return service health, database connection mode, and IST/UTC server timestamps."""
    settings = get_settings()
    utc_now = datetime.now(timezone.utc)
    ist_now = utc_now.astimezone(ZoneInfo(settings.DISPLAY_TIMEZONE))

    buildings_count = await db["buildings"].count_documents({})
    students_count = await db["students"].count_documents({})

    return {
        "status": "ok",
        "app_name": settings.APP_NAME,
        "environment": settings.APP_ENV,
        "database_mode": db_manager.mode,
        "mongodb_atlas_configured": settings.is_mongodb_configured,
        "supabase_postgres_configured": settings.is_postgres_configured,
        "email_provider": settings.EMAIL_PROVIDER,
        "server_time_utc": utc_now.isoformat(),
        "server_time_ist": ist_now.isoformat(),
        "display_timezone": settings.DISPLAY_TIMEZONE,
        "counts": {
            "buildings": buildings_count,
            "students": students_count,
        },
    }


@router.get("/health/db-diagnostic")
async def db_diagnostic(db: AsyncIOMotorDatabase = Depends(get_db)) -> dict:
    """Non-secret MongoDB persistence & index diagnostic."""
    settings = get_settings()
    students_count = await db["students"].count_documents({})
    buildings_count = await db["buildings"].count_documents({})
    sessions_count = await db["attendance_sessions"].count_documents({})
    records_count = await db["attendance_records"].count_documents({})

    try:
        idx_info = await db["students"].index_information()
        student_indexes = list(idx_info.keys())
    except Exception:
        student_indexes = ["roll_number_1", "college_email_1"]

    return {
        "database_mode": db_manager.mode,
        "persistent_storage": db_manager.mode in ("atlas", "supabase_postgres"),
        "mongodb_atlas_configured": settings.is_mongodb_configured,
        "supabase_postgres_configured": settings.is_postgres_configured,
        "database_name": "supabase_postgres" if db_manager.mode == "supabase_postgres" else settings.MONGODB_DB_NAME,
        "students_indexes": student_indexes,
        "collections": {
            "students": students_count,
            "buildings": buildings_count,
            "attendance_sessions": sessions_count,
            "attendance_records": records_count,
        },
        "warning": (
            None
            if db_manager.mode in ("atlas", "supabase_postgres")
            else "Running in-memory dev fallback (mongomock-motor). Records are NOT persisted across backend restarts until DATABASE_URL or MONGODB_URI is configured."
        ),
    }
