"""
Presence schemas — request/response models for the presence system.
"""
from datetime import datetime
from typing import Optional
from pydantic import BaseModel


class HeartbeatResponse(BaseModel):
    """Response to POST /presence/heartbeat."""
    status: str = "online"
    last_seen: datetime
    message: str = "Heartbeat recorded"


class PresenceMeResponse(BaseModel):
    """Response to GET /presence/me — own presence status."""
    entity_id: str
    role: str                              # "user" or "worker"
    presence_status: str                   # "online" or "offline"
    availability_status: Optional[str] = None  # "available" / "busy" / "offline" — workers only
    last_seen: Optional[datetime] = None


class PresenceUserItem(BaseModel):
    """A user with presence info — for admin presence list."""
    id: str
    full_name: str
    email: str
    role: str
    presence_status: str
    last_seen: Optional[datetime] = None
    is_active: bool


class PresenceWorkerItem(BaseModel):
    """A worker with presence and availability info — for admin presence list."""
    id: str
    worker_id: str
    full_name: str
    email: str
    area: str
    presence_status: str
    availability_status: str
    last_seen: Optional[datetime] = None
    is_active: bool
    active_jobs: int = 0


class PresenceUpdateEvent(BaseModel):
    """WebSocket event broadcast when a user/worker presence changes."""
    type: str = "presence_update"
    user_id: str                  # UUID of user or worker
    role: str                     # "user" or "worker"
    status: str                   # "online" or "offline"
    availability_status: Optional[str] = None  # workers only
    last_seen: Optional[str] = None            # ISO timestamp string


class PresenceSummary(BaseModel):
    """Presence summary counts for admin dashboard."""
    users_online: int = 0
    workers_online: int = 0
    workers_available: int = 0
    workers_busy: int = 0
