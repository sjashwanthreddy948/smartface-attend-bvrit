"""Immutable audit logging service for security-sensitive and administrative actions."""

from datetime import datetime, timezone
from typing import Any, Dict, Optional
from motor.motor_asyncio import AsyncIOMotorDatabase


async def record_audit_log(
    db: AsyncIOMotorDatabase,
    *,
    action: str,
    resource_type: str,
    resource_id: Optional[str] = None,
    actor: Optional[dict] = None,
    details: Optional[Dict[str, Any]] = None,
) -> None:
    """Insert an audit log record with a UTC timestamp."""
    doc = {
        "actor_id": str(actor["_id"]) if actor and "_id" in actor else None,
        "actor_email": actor.get("email") if actor else None,
        "actor_role": actor.get("role") if actor else None,
        "action": action,
        "resource_type": resource_type,
        "resource_id": resource_id,
        "details": details or {},
        "created_at": datetime.now(timezone.utc),
    }
    await db["audit_logs"].insert_one(doc)
