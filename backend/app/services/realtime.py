"""In-process WebSocket connection manager for live HOD attendance monitoring."""

from datetime import datetime, timezone
from typing import Any, Dict, Set
from fastapi import WebSocket


class LiveAttendanceBroadcaster:
    """Manages authenticated HOD/Admin WebSocket connections for real-time events."""

    def __init__(self) -> None:
        self._connections: Set[WebSocket] = set()

    async def connect(self, websocket: WebSocket) -> None:
        await websocket.accept()
        self._connections.add(websocket)

    def disconnect(self, websocket: WebSocket) -> None:
        self._connections.discard(websocket)

    async def broadcast_event(self, event_type: str, payload: Dict[str, Any]) -> None:
        if not self._connections:
            return
        message = {
            "type": event_type,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "payload": payload,
        }
        stale: list[WebSocket] = []
        for ws in list(self._connections):
            try:
                await ws.send_json(message)
            except Exception:
                stale.append(ws)
        for ws in stale:
            self._connections.discard(ws)


live_broadcaster = LiveAttendanceBroadcaster()

