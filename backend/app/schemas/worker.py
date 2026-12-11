"""
Pydantic schemas for Worker — create, update, list, response, GPS location, and nearby search.
"""
import math
import uuid
from datetime import datetime
from typing import List, Literal, Optional
from pydantic import BaseModel, ConfigDict, EmailStr, Field, model_validator

from app.models.worker import AvailabilityStatus
from app.models.user import PresenceStatus

WorkerTypeLiteral = Literal["POTHOLE", "WASTE"]


def _validate_coords_pair(lat: Optional[float], lng: Optional[float]) -> None:
    if (lat is None) != (lng is None):
        raise ValueError("Both latitude and longitude must be provided together.")
    if lat is not None and lng is not None:
        if not (math.isfinite(lat) and math.isfinite(lng)):
            raise ValueError("Coordinates must be finite numbers.")
        if lat == 0.0 and lng == 0.0:
            raise ValueError("Invalid coordinates (0.0, 0.0).")


class WorkerCreate(BaseModel):
    """Fields required when an admin creates a worker account."""
    worker_id:    str         = Field(..., min_length=1, max_length=50, description="Human-readable ID e.g. WRK-001")
    full_name:    str         = Field(..., min_length=1, max_length=255)
    mobile:       str         = Field(..., min_length=6, max_length=20)
    email:        EmailStr
    password:     str         = Field(..., min_length=6, description="Temporary password (will be hashed)")
    area:         str         = Field(..., min_length=1, max_length=255, description="Zone / area label")
    worker_type:  WorkerTypeLiteral = Field(..., description="Mandatory specialization: POTHOLE or WASTE")
    latitude:     Optional[float] = Field(None, ge=-90.0,  le=90.0)
    longitude:    Optional[float] = Field(None, ge=-180.0, le=180.0)
    specialization: Optional[str] = Field(None, max_length=255)
    availability_status: AvailabilityStatus = AvailabilityStatus.available
    max_workload: int = Field(5, ge=1, le=50)

    @model_validator(mode="after")
    def check_coords(self):
        _validate_coords_pair(self.latitude, self.longitude)
        return self


class WorkerUpdate(BaseModel):
    """All fields optional for PUT/PATCH updates."""
    full_name:    Optional[str]               = Field(None, max_length=255)
    mobile:       Optional[str]               = Field(None, max_length=20)
    email:        Optional[EmailStr]          = None
    area:         Optional[str]               = Field(None, max_length=255)
    worker_type:  Optional[WorkerTypeLiteral] = None
    latitude:     Optional[float]             = Field(None, ge=-90.0,  le=90.0)
    longitude:    Optional[float]             = Field(None, ge=-180.0, le=180.0)
    specialization: Optional[str]            = Field(None, max_length=255)
    availability_status: Optional[AvailabilityStatus] = None
    is_active:    Optional[bool]              = None
    max_workload: Optional[int]               = Field(None, ge=1, le=50)

    @model_validator(mode="after")
    def check_coords(self):
        _validate_coords_pair(self.latitude, self.longitude)
        return self


class WorkerLocationUpdate(BaseModel):
    """Authenticated worker GPS update — identity is strictly derived from JWT."""
    model_config = ConfigDict(extra="forbid")

    latitude:   float           = Field(..., ge=-90.0, le=90.0)
    longitude:  float           = Field(..., ge=-180.0, le=180.0)
    accuracy_m: Optional[float] = Field(None, ge=0.0, le=50000.0)

    @model_validator(mode="after")
    def check_coords(self):
        _validate_coords_pair(self.latitude, self.longitude)
        if self.accuracy_m is not None and not math.isfinite(self.accuracy_m):
            raise ValueError("accuracy_m must be finite.")
        return self


class WorkerLocationResponse(BaseModel):
    status:              str = "updated"
    latitude:            float
    longitude:           float
    location_updated_at: datetime
    location_accuracy_m: Optional[float] = None


class ResetPasswordRequest(BaseModel):
    new_password: str = Field(..., min_length=6)


class WorkerResponse(BaseModel):
    """Full worker details — password_hash never included."""
    id:                  uuid.UUID
    worker_id:           str
    full_name:           str
    mobile:              str
    email:               str
    area:                str
    worker_type:         Optional[str] = None
    latitude:            Optional[float]
    longitude:           Optional[float]
    location_updated_at: Optional[datetime] = None
    location_accuracy_m: Optional[float] = None
    specialization:      Optional[str]
    availability_status: AvailabilityStatus
    is_active:           bool
    max_workload:        int
    created_at:          datetime
    updated_at:          datetime
    presence_status:     PresenceStatus = PresenceStatus.offline
    last_seen:           Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class WorkerListItem(BaseModel):
    """Compact row for admin worker table."""
    id:                   uuid.UUID
    worker_id:            str
    full_name:            str
    area:                 str
    mobile:               str
    email:                str
    worker_type:          Optional[str] = None
    specialization:       Optional[str] = None
    availability_status:  AvailabilityStatus
    is_active:            bool
    active_jobs:          int = 0
    max_workload:         int = 5
    presence_status:      PresenceStatus = PresenceStatus.offline
    last_seen:            Optional[datetime] = None
    latitude:             Optional[float] = None
    longitude:            Optional[float] = None
    location_updated_at:  Optional[datetime] = None
    location_accuracy_m:  Optional[float] = None
    location_fresh:       bool = False
    location_age_seconds: Optional[int] = None

    model_config = ConfigDict(from_attributes=True)


class WorkerNearbyItem(WorkerResponse):
    """Eligible nearby worker ranked 1..10 by Haversine straight-line distance."""
    rank:                 int = 1
    distance_km:          float
    distance_type:        str = "straight_line_haversine"
    active_jobs:          int = 0
    location_fresh:       bool = True
    location_age_seconds: Optional[int] = None


class WorkerNearbyResponse(BaseModel):
    complaint_id:             uuid.UUID
    complaint_type:           str
    max_workers:              int = 10
    max_location_age_seconds: int
    distance_note:            str
    total_eligible:           int
    message:                  Optional[str] = None
    workers:                  List[WorkerNearbyItem]
