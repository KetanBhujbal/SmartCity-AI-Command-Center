"""
Pydantic schemas for Worker — create, update, list, response, and nearby.
"""
import uuid
from datetime import datetime
from typing import Optional
from pydantic import BaseModel, EmailStr, Field, ConfigDict

from app.models.worker import AvailabilityStatus
from app.models.user import PresenceStatus


class WorkerCreate(BaseModel):
    """Fields required when an admin creates a worker account."""
    worker_id:    str         = Field(..., min_length=1, max_length=50,  description="Human-readable ID e.g. WRK-001")
    full_name:    str         = Field(..., min_length=1, max_length=255)
    mobile:       str         = Field(..., min_length=6, max_length=20)
    email:        EmailStr
    password:     str         = Field(..., min_length=6,  description="Temporary password (will be hashed)")
    area:         str         = Field(..., min_length=1, max_length=255, description="Zone / area label")
    latitude:     Optional[float] = Field(None, ge=-90.0,  le=90.0)
    longitude:    Optional[float] = Field(None, ge=-180.0, le=180.0)
    specialization: Optional[str] = Field(None, max_length=255)
    availability_status: AvailabilityStatus = AvailabilityStatus.available
    max_workload: int = Field(5, ge=1, le=50)


class WorkerUpdate(BaseModel):
    """All fields optional for PATCH-style updates."""
    full_name:    Optional[str]               = Field(None, max_length=255)
    mobile:       Optional[str]               = Field(None, max_length=20)
    email:        Optional[EmailStr]          = None
    area:         Optional[str]               = Field(None, max_length=255)
    latitude:     Optional[float]             = Field(None, ge=-90.0,  le=90.0)
    longitude:    Optional[float]             = Field(None, ge=-180.0, le=180.0)
    specialization: Optional[str]            = Field(None, max_length=255)
    availability_status: Optional[AvailabilityStatus] = None
    is_active:    Optional[bool]              = None
    max_workload: Optional[int]               = Field(None, ge=1, le=50)


class ResetPasswordRequest(BaseModel):
    new_password: str = Field(..., min_length=6)


class WorkerResponse(BaseModel):
    """Full worker details — password_hash never included."""
    id:               uuid.UUID
    worker_id:        str
    full_name:        str
    mobile:           str
    email:            str
    area:             str
    latitude:         Optional[float]
    longitude:        Optional[float]
    specialization:   Optional[str]
    availability_status: AvailabilityStatus
    is_active:        bool
    max_workload:     int
    created_at:       datetime
    updated_at:       datetime
    # Presence fields — server-controlled, read-only for clients
    presence_status:  PresenceStatus = PresenceStatus.offline
    last_seen:        Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class WorkerListItem(BaseModel):
    """Compact row for admin worker table."""
    id:               uuid.UUID
    worker_id:        str
    full_name:        str
    area:             str
    mobile:           str
    email:            str
    availability_status: AvailabilityStatus
    is_active:        bool
    active_jobs:      int = 0        # injected by service
    # Presence fields
    presence_status:  PresenceStatus = PresenceStatus.offline
    last_seen:        Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class WorkerNearbyItem(WorkerResponse):
    """Worker with distance from a target location (for nearest-worker display)."""
    distance_km: float = 0.0
    active_jobs: int   = 0
