"""
Pydantic schemas for WorkerAssignment — request bodies and response shapes.
"""
import uuid
from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, Field, ConfigDict

from app.models.worker_assignment import AssignmentStatus


# ── Inbound ───────────────────────────────────────────────────────────────────

class AssignRequest(BaseModel):
    """Body: POST /api/v1/assignments/ — assign an eligible Top 10 worker to a complaint."""
    complaint_id: uuid.UUID = Field(..., description="Complaint report UUID")
    worker_id:    uuid.UUID = Field(..., description="Worker UUID (db primary key)")
    note:         Optional[str] = Field(None, max_length=500, description="Optional admin note")
    radius_km:    Optional[float] = Field(
        None,
        description="Deprecated (ignored): assignment validates current Top 10 nearest eligible workers.",
    )


class ReassignRequest(BaseModel):
    """Body: POST /api/v1/assignments/reassign/{report_id}"""
    new_worker_id: uuid.UUID = Field(..., description="UUID of the new worker")
    reason:        Optional[str] = Field(None, max_length=500)
    radius_km:     Optional[float] = Field(
        None,
        description="Deprecated (ignored): reassignment validates current Top 10 nearest eligible workers.",
    )


class RejectRequest(BaseModel):
    """Body: PATCH /api/v1/assignments/{id}/reject — admin rejects worker's completion."""
    reason: str = Field(..., min_length=1, max_length=1000)


# ── Nested embedded schemas ───────────────────────────────────────────────────

class AssignedWorkerInfo(BaseModel):
    """Compact worker info embedded in assignment response."""
    id:          uuid.UUID
    worker_id:   str
    full_name:   str
    mobile:      str
    area:        str
    worker_type: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class AssignedByInfo(BaseModel):
    """Admin who created the assignment."""
    id:        uuid.UUID
    full_name: str
    email:     str

    model_config = ConfigDict(from_attributes=True)


# ── Outbound ──────────────────────────────────────────────────────────────────

class AssignmentResponse(BaseModel):
    """Standard assignment response."""
    id:               uuid.UUID
    complaint_id:     uuid.UUID
    worker_id:        uuid.UUID
    assigned_by:      Optional[uuid.UUID]
    assigned_at:      datetime
    started_at:       Optional[datetime]
    completed_at:     Optional[datetime]
    status:           AssignmentStatus
    completion_notes: Optional[str]
    after_image_url:  Optional[str]
    rejection_reason: Optional[str]
    is_current:       bool

    # Embedded details
    worker:            Optional[AssignedWorkerInfo] = None
    assigned_by_user:  Optional[AssignedByInfo]    = None

    model_config = ConfigDict(from_attributes=True)


class AssignmentHistoryItem(BaseModel):
    """Compact row for assignment history list."""
    id:           uuid.UUID
    worker_id:    uuid.UUID
    worker_name:  Optional[str] = None
    assigned_at:  datetime
    completed_at: Optional[datetime]
    status:       AssignmentStatus
    is_current:   bool

    model_config = ConfigDict(from_attributes=True)
