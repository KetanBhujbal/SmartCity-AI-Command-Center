"""
Workers router — admin-only worker management endpoints.

All endpoints require admin JWT.

Endpoints:
  POST   /api/v1/workers/                   Create worker
  GET    /api/v1/workers/                   List all workers (with active job count)
  GET    /api/v1/workers/{id}               Get worker details
  PUT    /api/v1/workers/{id}               Update worker
  DELETE /api/v1/workers/{id}               Deactivate worker
  POST   /api/v1/workers/{id}/reset-password  Reset worker password
  GET    /api/v1/workers/{id}/stats         Worker performance stats
  GET    /api/v1/workers/{id}/assignments   Worker's assignment history
  GET    /api/v1/workers/nearby/{report_id} Nearby workers for a complaint (sorted by distance)
"""
import uuid
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Path, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.user import User
from app.models.pothole_report import PotholeReport
from app.models.worker import Worker
from app.schemas.worker import (
    WorkerCreate,
    WorkerUpdate,
    WorkerLocationUpdate,
    WorkerLocationResponse,
    WorkerResponse,
    WorkerListItem,
    WorkerNearbyResponse,
    ResetPasswordRequest,
)
from app.schemas.assignment import AssignmentResponse
from app.services import worker_service
from app.utils.security import require_admin, require_worker

router = APIRouter(prefix="/workers", tags=["Workers"])


# ── POST /workers/ ────────────────────────────────────────────────────────────

@router.post(
    "/",
    response_model=WorkerResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create worker account (admin only)",
)
def create_worker(
    payload: WorkerCreate,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    """Create a new field worker account. No public signup — admin only."""
    return worker_service.create_worker(db, payload)


# ── GET /workers/ ─────────────────────────────────────────────────────────────

@router.get(
    "/",
    response_model=List[WorkerListItem],
    summary="List all workers (admin only)",
)
def list_workers(
    worker_type: Optional[str] = Query(
        None, description="Optional specialization filter: POTHOLE, WASTE, or UNCLASSIFIED"
    ),
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    """Return all workers with specialization, current active job counts, and GPS freshness."""
    return worker_service.list_workers(db, worker_type=worker_type)


# ── POST /workers/location ───────────────────────────────────────────────────

@router.post(
    "/location",
    response_model=WorkerLocationResponse,
    summary="Update authenticated worker GPS coordinates (worker only)",
)
def update_own_location(
    payload: WorkerLocationUpdate,
    current_worker: Worker = Depends(require_worker),
    db: Session = Depends(get_db),
):
    """Update live GPS location for the authenticated worker derived exclusively from JWT."""
    worker = worker_service.update_worker_location(
        db,
        current_worker.id,
        latitude=payload.latitude,
        longitude=payload.longitude,
        accuracy_m=payload.accuracy_m,
    )
    return WorkerLocationResponse(
        status="updated",
        latitude=worker.latitude,
        longitude=worker.longitude,
        location_updated_at=worker.location_updated_at,
        location_accuracy_m=worker.location_accuracy_m,
    )


# ── GET /workers/performance ──────────────────────────────────────────────────

@router.get(
    "/performance",
    summary="Worker performance analytics (admin only)",
)
def worker_performance(
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    """Return performance stats for all active workers."""
    return worker_service.get_all_worker_stats(db)


# ── GET /workers/nearby/{report_id} ──────────────────────────────────────────

@router.get(
    "/nearby/{report_id}",
    response_model=WorkerNearbyResponse,
    summary="Get Top 10 nearest eligible workers for a complaint (admin only)",
    description=(
        "Returns up to 10 nearest eligible active/online/available workers matching the complaint type "
        "with GPS updated within 120s, sorted by straight-line Haversine distance ASC, active workload ASC, "
        "and worker_id ASC."
    ),
)
def nearby_workers(
    report_id: uuid.UUID = Path(..., description="Complaint report UUID"),
    radius_km: Optional[float] = Query(
        None,
        deprecated=True,
        description="Deprecated (ignored): endpoint now automatically returns the Top 10 nearest eligible workers.",
    ),
    limit: int = Query(10, ge=1, le=10),
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    del radius_km  # Legacy param accepted for compatibility only; Top 10 matching enforces no distance cutoff.
    report = db.query(PotholeReport).filter(PotholeReport.id == report_id).first()
    if not report:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found")

    return worker_service.find_nearby_workers(
        db,
        report=report,
        limit=limit,
    )


# ── GET /workers/{id} ─────────────────────────────────────────────────────────

@router.get(
    "/{worker_pk}",
    response_model=WorkerResponse,
    summary="Get worker details (admin only)",
)
def get_worker(
    worker_pk: uuid.UUID = Path(..., description="Worker database UUID"),
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    return worker_service.get_worker_by_id(db, worker_pk)


# ── PUT /workers/{id} ─────────────────────────────────────────────────────────

@router.put(
    "/{worker_pk}",
    response_model=WorkerResponse,
    summary="Update worker (admin only)",
)
def update_worker(
    worker_pk: uuid.UUID = Path(...),
    payload: WorkerUpdate = ...,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    return worker_service.update_worker(db, worker_pk, payload)


# ── DELETE /workers/{id} ──────────────────────────────────────────────────────

@router.delete(
    "/{worker_pk}",
    response_model=WorkerResponse,
    summary="Deactivate worker (admin only)",
    description="Marks the worker as inactive and offline. Does not delete the account.",
)
def deactivate_worker(
    worker_pk: uuid.UUID = Path(...),
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    return worker_service.deactivate_worker(db, worker_pk)


# ── PATCH /workers/{id}/activate ─────────────────────────────────────────────

@router.patch(
    "/{worker_pk}/activate",
    response_model=WorkerResponse,
    summary="Reactivate a deactivated worker (admin only)",
    description="Sets is_active=True and availability_status=available so the worker can log in and receive assignments again.",
)
def activate_worker(
    worker_pk: uuid.UUID = Path(...),
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    return worker_service.activate_worker(db, worker_pk)


# ── POST /workers/{id}/reset-password ────────────────────────────────────────

@router.post(
    "/{worker_pk}/reset-password",
    response_model=WorkerResponse,
    summary="Reset worker password (admin only)",
)
def reset_worker_password(
    worker_pk: uuid.UUID = Path(...),
    payload: ResetPasswordRequest = ...,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    return worker_service.reset_password(db, worker_pk, payload.new_password)


# ── GET /workers/{id}/stats ───────────────────────────────────────────────────

@router.get(
    "/{worker_pk}/stats",
    summary="Worker performance stats (admin only)",
)
def worker_stats(
    worker_pk: uuid.UUID = Path(...),
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    return worker_service.get_worker_stats(db, worker_pk)


# ── GET /workers/{id}/assignments ─────────────────────────────────────────────

@router.get(
    "/{worker_pk}/assignments",
    summary="Worker assignment history (admin only)",
)
def worker_assignments(
    worker_pk: uuid.UUID = Path(...),
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    from app.models.worker_assignment import WorkerAssignment
    assignments = (
        db.query(WorkerAssignment)
        .filter(WorkerAssignment.worker_id == worker_pk)
        .order_by(WorkerAssignment.assigned_at.desc())
        .all()
    )
    return [
        {
            "id": str(a.id),
            "complaint_id": str(a.complaint_id),
            "assigned_at": a.assigned_at.isoformat(),
            "started_at": a.started_at.isoformat() if a.started_at else None,
            "completed_at": a.completed_at.isoformat() if a.completed_at else None,
            "status": a.status.value,
            "is_current": a.is_current,
            "completion_notes": a.completion_notes,
            "after_image_url": a.after_image_url,
        }
        for a in assignments
    ]
