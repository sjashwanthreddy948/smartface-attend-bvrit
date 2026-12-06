"""Pydantic model for immutable audit log entries."""

from datetime import datetime
from typing import Any, Dict, Optional
from pydantic import BaseModel


class AuditLogOut(BaseModel):
    id: str
    actor_id: Optional[str] = None
    actor_email: Optional[str] = None
    actor_role: Optional[str] = None
    action: str
    resource_type: str
    resource_id: Optional[str] = None
    details: Dict[str, Any] = {}
    created_at: datetime
