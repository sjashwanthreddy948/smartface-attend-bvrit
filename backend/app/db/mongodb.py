"""MongoDB Atlas connection manager with explicit development in-memory fallback."""

from typing import Any, Optional
from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase
from mongomock_motor import AsyncMongoMockClient

from app.core.config import get_settings
from app.db.postgres_adapter import AsyncPostgresDatabase


class DatabaseManager:
    client: Optional[Any] = None
    db: Optional[Any] = None
    mode: str = "disconnected"  # "supabase_postgres" | "atlas" | "in_memory_dev_fallback" | "disconnected"


db_manager = DatabaseManager()


async def connect_to_mongo() -> AsyncIOMotorDatabase:
    """Connect to MongoDB Atlas (or in-memory fallback in dev if MONGODB_URI is unconfigured)."""
    settings = get_settings()

    if settings.is_postgres_configured:
        pg_db = AsyncPostgresDatabase(settings.postgres_dsn)
        await pg_db.init_schema()
        db_manager.client = pg_db
        db_manager.db = pg_db
        db_manager.mode = "supabase_postgres"
    elif settings.is_mongodb_configured:
        client = AsyncIOMotorClient(settings.MONGODB_URI, serverSelectionTimeoutMS=5000)
        db = client[settings.MONGODB_DB_NAME]
        await client.admin.command("ping")
        db_manager.client = client
        db_manager.db = db
        db_manager.mode = "atlas"
    elif settings.APP_ENV == "development":
        client = AsyncMongoMockClient()
        db = client[settings.MONGODB_DB_NAME]
        db_manager.client = client
        db_manager.db = db
        db_manager.mode = "in_memory_dev_fallback"
    else:
        raise RuntimeError(
            "Neither DATABASE_URL (Supabase) nor MONGODB_URI (Atlas) is configured. Refusing to start in non-development mode."
        )

    await ensure_indexes(db_manager.db)
    return db_manager.db


async def close_mongo_connection() -> None:
    if db_manager.client is not None:
        db_manager.client.close()
    db_manager.client = None
    db_manager.db = None
    db_manager.mode = "disconnected"


async def ensure_indexes(db: AsyncIOMotorDatabase) -> None:
    """Create required database indexes for users, students, geofences, sessions, and attendance."""
    await db["users"].create_index("email", unique=True)
    await db["buildings"].create_index("code", unique=True)
    await db["seminar_halls"].create_index([("building_id", 1), ("name", 1)], unique=True)
    await db["audit_logs"].create_index([("created_at", -1)])

    # Phase 3-6 collection indexes prepared upfront
    await db["students"].create_index("roll_number", unique=True)
    await db["students"].create_index("college_email", unique=True)
    await db["attendance_sessions"].create_index("session_code", unique=True)
    await db["attendance_sessions"].create_index("building_id")
    await db["attendance_records"].create_index([("student_id", 1), ("session_id", 1)], unique=True)
    await db["attendance_records"].create_index([("timestamp", -1)])
    await db["suspicious_events"].create_index("review_status")
    await db["qr_challenges"].create_index("challenge_id", unique=True)
    await db["qr_challenges"].create_index("expires_at")
    await db["face_verification_tickets"].create_index("ticket_id", unique=True)
    await db["face_verification_tickets"].create_index("expires_at")
    await db["qr_checkpoint_records"].create_index([("student_id", 1), ("challenge_id", 1)], unique=True)
    await db["ble_beacons"].create_index([("building_id", 1), ("beacon_id", 1)], unique=True)


def get_database() -> AsyncIOMotorDatabase:
    if db_manager.db is None:
        raise RuntimeError("Database is not initialized.")
    return db_manager.db
