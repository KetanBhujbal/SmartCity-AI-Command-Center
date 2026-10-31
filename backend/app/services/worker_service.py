"""
Worker service — business logic for worker management.

Responsibilities:
  - CRUD for Worker accounts (admin only)
  - Haversine distance calculation
  - Nearby worker ranking
  - Worker availability management
  - Worker performance analytics
"""
import math
import uuid
from datetime import datetime, timezone
from typing import Optional, List

from fastapi import HTTPException, status
from sqlalchemy.orm import Session
from sqlalchemy import func

from app.models.worker import Worker, AvailabilityStatus
from app.models.user import PresenceStatus
from app.models.worker_assignment import WorkerAssignment, AssignmentStatus
from app.schemas.worker import WorkerCreate, WorkerUpdate, WorkerNearbyItem
from app.utils.security import hash_password, verify_password


# ── Haversine distance formula ────────────────────────────────────────────────

def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """
    Calculate the great-circle distance between two points on earth (km).
    Uses the Haversine formula.
    """
    R = 6371.0  # Earth radius in km
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlam = math.radians(lon2 - lon1)

    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlam / 2) ** 2
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return R * c


# ── Active job count helper ───────────────────────────────────────────────────

def _active_job_count(db: Session, worker_pk: uuid.UUID) -> int:
    """Count assignments that are currently active (not resolved/reassigned)."""
    active_statuses = [
        AssignmentStatus.assigned,
        AssignmentStatus.in_progress,
        AssignmentStatus.completed_by_worker,
    ]
    return (
        db.query(func.count(WorkerAssignment.id))
        .filter(
            WorkerAssignment.worker_id == worker_pk,
            WorkerAssignment.is_current == True,
            WorkerAssignment.status.in_(active_statuses),
        )
        .scalar()
        or 0
    )


# ── CRUD ──────────────────────────────────────────────────────────────────────

def create_worker(db: Session, data: WorkerCreate) -> Worker:
    """Create a new worker account. Admin only."""
    # Check unique worker_id
    if db.query(Worker).filter(Worker.worker_id == data.worker_id).first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Worker ID '{data.worker_id}' is already taken.",
        )
    # Check unique email
    if db.query(Worker).filter(Worker.email == data.email).first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email already registered to another worker.",
        )

    worker = Worker(
        worker_id=data.worker_id,
        full_name=data.full_name,
        mobile=data.mobile,
        email=data.email,
        password_hash=hash_password(data.password),
        area=data.area,
        latitude=data.latitude,
        longitude=data.longitude,
        specialization=data.specialization,
        availability_status=data.availability_status,
        max_workload=data.max_workload,
        is_active=True,
    )
    db.add(worker)
    db.commit()
    db.refresh(worker)
    return worker


def get_worker_by_id(db: Session, worker_pk: uuid.UUID) -> Worker:
    worker = db.query(Worker).filter(Worker.id == worker_pk).first()
    if not worker:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Worker not found")
    return worker


def get_worker_by_worker_id(db: Session, worker_id_str: str) -> Optional[Worker]:
    """Look up by human-readable worker_id string (e.g. WRK-001)."""
    return db.query(Worker).filter(Worker.worker_id == worker_id_str).first()


def get_worker_by_email(db: Session, email: str) -> Optional[Worker]:
    return db.query(Worker).filter(Worker.email == email).first()


def list_workers(db: Session) -> list:
    """Return all workers with their active job counts and presence info."""
    workers = db.query(Worker).order_by(Worker.created_at.desc()).all()
    result = []
    for w in workers:
        active = _active_job_count(db, w.id)
        item = {
            "id": w.id,
            "worker_id": w.worker_id,
            "full_name": w.full_name,
            "area": w.area,
            "mobile": w.mobile,
            "email": w.email,
            "availability_status": w.availability_status,
            "is_active": w.is_active,
            "active_jobs": active,
            "presence_status": w.presence_status,
            "last_seen": w.last_seen,
        }
        result.append(item)
    return result


def update_worker(db: Session, worker_pk: uuid.UUID, data: WorkerUpdate) -> Worker:
    worker = get_worker_by_id(db, worker_pk)

    # Check email uniqueness if changing email
    if data.email and data.email != worker.email:
        if db.query(Worker).filter(Worker.email == data.email, Worker.id != worker_pk).first():
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Email already in use by another worker.",
            )

    update_data = data.model_dump(exclude_unset=True)
    for key, val in update_data.items():
        setattr(worker, key, val)

    worker.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(worker)
    return worker


def reset_password(db: Session, worker_pk: uuid.UUID, new_password: str) -> Worker:
    worker = get_worker_by_id(db, worker_pk)
    worker.password_hash = hash_password(new_password)
    worker.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(worker)
    return worker


def deactivate_worker(db: Session, worker_pk: uuid.UUID) -> Worker:
    worker = get_worker_by_id(db, worker_pk)
    worker.is_active = False
    worker.availability_status = AvailabilityStatus.offline
    worker.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(worker)
    return worker


def activate_worker(db: Session, worker_pk: uuid.UUID) -> Worker:
    worker = get_worker_by_id(db, worker_pk)
    worker.is_active = True
    worker.availability_status = AvailabilityStatus.available
    worker.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(worker)
    return worker


# ── Availability management ───────────────────────────────────────────────────

def refresh_worker_availability(db: Session, worker_pk: uuid.UUID) -> None:
    """
    Auto-update worker availability based on active job count vs max_workload.
    Called after assignment status changes.
    """
    from app.config import get_settings
    worker = db.query(Worker).filter(Worker.id == worker_pk).first()
    if not worker or not worker.is_active:
        return

    active = _active_job_count(db, worker_pk)
    if active == 0:
        worker.availability_status = AvailabilityStatus.available
    elif active >= worker.max_workload:
        worker.availability_status = AvailabilityStatus.busy
    else:
        # Has jobs but below limit — keep as busy to signal workload
        worker.availability_status = AvailabilityStatus.busy

    worker.updated_at = datetime.now(timezone.utc)
    db.commit()


# ── Nearest-worker ranking ────────────────────────────────────────────────────

def find_nearby_workers(
    db: Session,
    target_lat: float,
    target_lng: float,
    limit: int = 10,
    only_available: bool = True,
) -> List[WorkerNearbyItem]:
    """
    Return workers sorted by Haversine distance to (target_lat, target_lng).

    Worker assignment workflow:
      New Pothole → ONLINE Workers → AVAILABLE Workers → GPS Distance → Nearest → Admin selects

    Args:
        only_available: If True (default), only return ONLINE + AVAILABLE workers.
                        Set to False to include all active workers regardless of presence.
        limit: Max results to return.
    """
    query = db.query(Worker).filter(Worker.is_active == True)

    if only_available:
        # Presence filter: ONLINE workers only
        query = query.filter(Worker.presence_status == PresenceStatus.online)
        # Availability filter: only workers ready for new work
        query = query.filter(Worker.availability_status == AvailabilityStatus.available)

    workers = query.all()

    result = []
    for w in workers:
        if w.latitude is None or w.longitude is None:
            dist_km = 9999.0  # Unknown location — rank last
        else:
            dist_km = haversine_km(target_lat, target_lng, w.latitude, w.longitude)

        active_jobs = _active_job_count(db, w.id)

        item = WorkerNearbyItem(
            id=w.id,
            worker_id=w.worker_id,
            full_name=w.full_name,
            mobile=w.mobile,
            email=w.email,
            area=w.area,
            latitude=w.latitude,
            longitude=w.longitude,
            specialization=w.specialization,
            availability_status=w.availability_status,
            is_active=w.is_active,
            max_workload=w.max_workload,
            created_at=w.created_at,
            updated_at=w.updated_at,
            presence_status=w.presence_status,
            last_seen=w.last_seen,
            distance_km=round(dist_km, 2),
            active_jobs=active_jobs,
        )
        result.append(item)

    # Sort: available workers first, then by distance
    result.sort(key=lambda x: (
        0 if x.availability_status == AvailabilityStatus.available else 1,
        x.distance_km,
    ))

    return result[:limit]


# ── Performance analytics ─────────────────────────────────────────────────────

def get_worker_stats(db: Session, worker_pk: uuid.UUID) -> dict:
    """Return performance stats for a single worker."""
    worker = get_worker_by_id(db, worker_pk)

    total_assigned = (
        db.query(func.count(WorkerAssignment.id))
        .filter(WorkerAssignment.worker_id == worker_pk)
        .scalar() or 0
    )
    total_completed = (
        db.query(func.count(WorkerAssignment.id))
        .filter(
            WorkerAssignment.worker_id == worker_pk,
            WorkerAssignment.status.in_([AssignmentStatus.completed_by_worker, AssignmentStatus.resolved]),
        )
        .scalar() or 0
    )
    active_jobs = _active_job_count(db, worker_pk)

    # Average completion time (hours) for resolved assignments
    avg_hours = None
    completed_rows = (
        db.query(WorkerAssignment)
        .filter(
            WorkerAssignment.worker_id == worker_pk,
            WorkerAssignment.status == AssignmentStatus.resolved,
            WorkerAssignment.completed_at.isnot(None),
        )
        .all()
    )
    if completed_rows:
        durations = []
        for r in completed_rows:
            delta = r.completed_at - r.assigned_at
            durations.append(delta.total_seconds() / 3600)
        avg_hours = round(sum(durations) / len(durations), 1)

    return {
        "worker_id": worker.worker_id,
        "full_name": worker.full_name,
        "area": worker.area,
        "availability_status": worker.availability_status.value,
        "active_jobs": active_jobs,
        "total_assigned": total_assigned,
        "total_completed": total_completed,
        "avg_completion_hours": avg_hours,
    }


def get_all_worker_stats(db: Session) -> list:
    """Return performance stats for all active workers."""
    workers = db.query(Worker).filter(Worker.is_active == True).all()
    return [get_worker_stats(db, w.id) for w in workers]
