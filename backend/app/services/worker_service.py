"""
Worker service — business logic for worker management, GPS location, Haversine,
and specialization + radius eligibility.
"""
import math
import uuid
from datetime import datetime, timezone
from typing import List, Optional, Tuple

from fastapi import HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.pothole_report import PotholeReport
from app.models.user import PresenceStatus
from app.models.worker import AvailabilityStatus, Worker
from app.models.worker_assignment import AssignmentStatus, WorkerAssignment
from app.schemas.worker import (
    WorkerCreate,
    WorkerNearbyItem,
    WorkerNearbyResponse,
    WorkerUpdate,
)
from app.utils.security import hash_password

_ACTIVE_ASSIGNMENT_STATUSES = [
    AssignmentStatus.assigned,
    AssignmentStatus.in_progress,
    AssignmentStatus.completed_by_worker,
]

_DISTANCE_NOTE = (
    "Straight-line Haversine distance in km (not driving distance or estimated travel time)."
)


# ── Helpers: Coordinates, Haversine, Freshness ────────────────────────────────

def has_valid_coords(lat: Optional[float], lng: Optional[float]) -> bool:
    if lat is None or lng is None:
        return False
    if not (math.isfinite(lat) and math.isfinite(lng)):
        return False
    if not (-90.0 <= lat <= 90.0 and -180.0 <= lng <= 180.0):
        return False
    if lat == 0.0 and lng == 0.0:
        return False
    return True


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Calculate the great-circle straight-line distance between two coordinates (km)."""
    R = 6371.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlam = math.radians(lon2 - lon1)

    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlam / 2) ** 2
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return R * c


def compute_location_freshness(
    location_updated_at: Optional[datetime],
    *,
    now: Optional[datetime] = None,
    max_age_seconds: Optional[int] = None,
) -> Tuple[bool, Optional[int]]:
    """Return (is_fresh, age_seconds) for worker GPS timestamp."""
    if location_updated_at is None:
        return False, None
    ref_now = now or datetime.now(timezone.utc)
    ts = location_updated_at
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=timezone.utc)
    age = max(0, int((ref_now - ts).total_seconds()))
    limit = max_age_seconds if max_age_seconds is not None else get_settings().worker_location_max_age_seconds
    return age <= limit, age


def _active_job_count(db: Session, worker_pk: uuid.UUID) -> int:
    """Count assignments that are currently active (not resolved/reassigned)."""
    return (
        db.query(func.count(WorkerAssignment.id))
        .filter(
            WorkerAssignment.worker_id == worker_pk,
            WorkerAssignment.is_current == True,  # noqa: E712
            WorkerAssignment.status.in_(_ACTIVE_ASSIGNMENT_STATUSES),
        )
        .scalar()
        or 0
    )


# ── CRUD ──────────────────────────────────────────────────────────────────────

def create_worker(db: Session, data: WorkerCreate) -> Worker:
    """Create a new worker account with mandatory specialization. Admin only."""
    if db.query(Worker).filter(Worker.worker_id == data.worker_id).first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Worker ID '{data.worker_id}' is already taken.",
        )
    if db.query(Worker).filter(Worker.email == data.email).first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email already registered to another worker.",
        )

    now = datetime.now(timezone.utc)
    worker = Worker(
        worker_id=data.worker_id,
        full_name=data.full_name,
        mobile=data.mobile,
        email=data.email,
        password_hash=hash_password(data.password),
        area=data.area,
        worker_type=data.worker_type,
        latitude=data.latitude,
        longitude=data.longitude,
        location_updated_at=now if has_valid_coords(data.latitude, data.longitude) else None,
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
    return db.query(Worker).filter(Worker.worker_id == worker_id_str).first()


def get_worker_by_email(db: Session, email: str) -> Optional[Worker]:
    return db.query(Worker).filter(Worker.email == email).first()


def list_workers(db: Session, worker_type: Optional[str] = None) -> list:
    """Return workers with specialization, active job counts, presence, and GPS freshness."""
    query = db.query(Worker)
    if worker_type:
        ft = worker_type.strip().upper()
        if ft == "UNCLASSIFIED":
            query = query.filter(Worker.worker_type.is_(None))
        elif ft in ("POTHOLE", "WASTE"):
            query = query.filter(Worker.worker_type == ft)
        else:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Invalid worker_type filter. Use POTHOLE, WASTE, or UNCLASSIFIED.",
            )

    workers = query.order_by(Worker.created_at.desc()).all()
    now = datetime.now(timezone.utc)
    result = []
    for w in workers:
        active = _active_job_count(db, w.id)
        fresh, age_s = compute_location_freshness(w.location_updated_at, now=now)
        result.append({
            "id": w.id,
            "worker_id": w.worker_id,
            "full_name": w.full_name,
            "area": w.area,
            "mobile": w.mobile,
            "email": w.email,
            "worker_type": w.worker_type,
            "specialization": w.specialization,
            "availability_status": w.availability_status,
            "is_active": w.is_active,
            "active_jobs": active,
            "max_workload": w.max_workload,
            "presence_status": w.presence_status,
            "last_seen": w.last_seen,
            "latitude": w.latitude,
            "longitude": w.longitude,
            "location_updated_at": w.location_updated_at,
            "location_accuracy_m": w.location_accuracy_m,
            "location_fresh": fresh and has_valid_coords(w.latitude, w.longitude),
            "location_age_seconds": age_s,
        })
    return result


def update_worker(db: Session, worker_pk: uuid.UUID, data: WorkerUpdate) -> Worker:
    worker = get_worker_by_id(db, worker_pk)

    if data.email and data.email != worker.email:
        if db.query(Worker).filter(Worker.email == data.email, Worker.id != worker_pk).first():
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Email already in use by another worker.",
            )

    update_data = data.model_dump(exclude_unset=True)

    # Guard: prevent changing worker_type if worker has active assignments of a different complaint_type
    if "worker_type" in update_data and update_data["worker_type"] is not None:
        new_type = update_data["worker_type"]
        if new_type != worker.worker_type:
            active_rows = (
                db.query(WorkerAssignment, PotholeReport.complaint_type)
                .join(PotholeReport, PotholeReport.id == WorkerAssignment.complaint_id)
                .filter(
                    WorkerAssignment.worker_id == worker_pk,
                    WorkerAssignment.is_current == True,  # noqa: E712
                    WorkerAssignment.status.in_(_ACTIVE_ASSIGNMENT_STATUSES),
                )
                .all()
            )
            conflicting = [
                (ctype or "POTHOLE").upper()
                for _, ctype in active_rows
                if (ctype or "POTHOLE").upper() != new_type
            ]
            if conflicting:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=(
                        f"Cannot change specialization to {new_type} while worker has "
                        f"{len(conflicting)} active {conflicting[0]} assignment(s). "
                        "Complete or reassign active jobs first."
                    ),
                )

    coords_changed = "latitude" in update_data or "longitude" in update_data
    for key, val in update_data.items():
        setattr(worker, key, val)

    now = datetime.now(timezone.utc)
    if coords_changed and has_valid_coords(worker.latitude, worker.longitude):
        worker.location_updated_at = now
    elif coords_changed and worker.latitude is None and worker.longitude is None:
        worker.location_updated_at = None

    worker.updated_at = now
    db.commit()
    db.refresh(worker)
    return worker


def update_worker_location(
    db: Session,
    worker_pk: uuid.UUID,
    *,
    latitude: float,
    longitude: float,
    accuracy_m: Optional[float] = None,
) -> Worker:
    """Record authenticated worker GPS coordinates with server-side timestamp."""
    worker = get_worker_by_id(db, worker_pk)
    if not worker.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Worker account is inactive.",
        )

    now = datetime.now(timezone.utc)
    worker.latitude = latitude
    worker.longitude = longitude
    worker.location_accuracy_m = accuracy_m
    worker.location_updated_at = now
    worker.presence_status = PresenceStatus.online
    worker.last_seen = now
    worker.updated_at = now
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
    worker.presence_status = PresenceStatus.offline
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

def refresh_worker_availability(db: Session, worker_pk: uuid.UUID, commit: bool = True) -> None:
    """Auto-update worker availability based on active job count."""
    worker = db.query(Worker).filter(Worker.id == worker_pk).first()
    if not worker or not worker.is_active:
        return

    active = _active_job_count(db, worker_pk)
    if active == 0:
        worker.availability_status = AvailabilityStatus.available
    else:
        worker.availability_status = AvailabilityStatus.busy

    worker.updated_at = datetime.now(timezone.utc)
    if commit:
        db.commit()


# ── Single Authoritative Eligibility Evaluator ────────────────────────────────

def evaluate_worker_for_complaint(
    db: Session,
    worker: Worker,
    report: PotholeReport,
    *,
    now: Optional[datetime] = None,
    max_age_seconds: Optional[int] = None,
) -> Tuple[bool, Optional[str], Optional[float], int, bool, Optional[int]]:
    """
    Evaluate all eligibility criteria for assigning `worker` to `report`:
      1. Active worker account.
      2. Worker specialization configured and matches complaint_type.
      3. Worker on-duty / online presence.
      4. Worker available and strictly below max_workload.
      5. Valid worker coordinates present.
      6. Worker GPS location updated within max_age_seconds (default 120s).
      7. Valid complaint coordinates present.
    Straight-line Haversine distance is computed without any fixed distance cap.
    """
    ref_now = now or datetime.now(timezone.utc)
    active_jobs = _active_job_count(db, worker.id)
    fresh, age_s = compute_location_freshness(
        worker.location_updated_at, now=ref_now, max_age_seconds=max_age_seconds
    )

    complaint_type = (getattr(report, "complaint_type", None) or "POTHOLE").upper()

    if not worker.is_active:
        return False, "Worker account is inactive.", None, active_jobs, fresh, age_s

    if not worker.worker_type:
        return (
            False,
            "Worker specialization is not configured (Unclassified). Admin must set POTHOLE or WASTE specialization first.",
            None,
            active_jobs,
            fresh,
            age_s,
        )

    if worker.worker_type.upper() != complaint_type:
        return (
            False,
            f"Specialization mismatch: worker is {worker.worker_type} but complaint requires {complaint_type}.",
            None,
            active_jobs,
            fresh,
            age_s,
        )

    if worker.presence_status != PresenceStatus.online:
        return (
            False,
            "Worker is currently offline/off-duty and unavailable for new assignments.",
            None,
            active_jobs,
            fresh,
            age_s,
        )

    if worker.availability_status != AvailabilityStatus.available or active_jobs >= worker.max_workload:
        return (
            False,
            (
                f"Worker is not available for new assignments "
                f"(availability={worker.availability_status.value}, active_jobs={active_jobs}/{worker.max_workload})."
            ),
            None,
            active_jobs,
            fresh,
            age_s,
        )

    if not has_valid_coords(worker.latitude, worker.longitude):
        return (
            False,
            "Worker has no valid GPS coordinates reported.",
            None,
            active_jobs,
            fresh,
            age_s,
        )

    if not fresh:
        limit = max_age_seconds if max_age_seconds is not None else get_settings().worker_location_max_age_seconds
        age_desc = f"{age_s}s old" if age_s is not None else "never updated"
        return (
            False,
            f"Worker GPS location is stale ({age_desc}; maximum allowed age is {limit}s).",
            None,
            active_jobs,
            fresh,
            age_s,
        )

    if not has_valid_coords(report.latitude, report.longitude):
        return (
            False,
            "Complaint has invalid coordinates.",
            None,
            active_jobs,
            fresh,
            age_s,
        )

    dist_km = round(haversine_km(report.latitude, report.longitude, worker.latitude, worker.longitude), 4)
    return True, None, dist_km, active_jobs, True, age_s


# ── Nearest-worker Top 10 ranking ─────────────────────────────────────────────

def _collect_ranked_eligible_workers(
    db: Session,
    report: PotholeReport,
    *,
    now: Optional[datetime] = None,
) -> List[Tuple[Worker, float, int, bool, Optional[int]]]:
    cfg = get_settings()
    complaint_type = (getattr(report, "complaint_type", None) or "POTHOLE").upper()
    ref_now = now or datetime.now(timezone.utc)

    candidates = (
        db.query(Worker)
        .filter(
            Worker.is_active == True,  # noqa: E712
            Worker.worker_type == complaint_type,
        )
        .all()
    )

    ranked: List[Tuple[Worker, float, int, bool, Optional[int]]] = []
    for w in candidates:
        ok, _, dist_km, active_jobs, fresh, age_s = evaluate_worker_for_complaint(
            db,
            w,
            report,
            now=ref_now,
            max_age_seconds=cfg.worker_location_max_age_seconds,
        )
        if not ok or dist_km is None:
            continue
        ranked.append((w, dist_km, active_jobs, fresh, age_s))

    ranked.sort(key=lambda item: (item[1], item[2], item[0].worker_id))
    return ranked


def get_ranked_eligible_workers(
    db: Session,
    report: PotholeReport,
    *,
    now: Optional[datetime] = None,
    limit: Optional[int] = None,
) -> List[Tuple[Worker, float, int, bool, Optional[int]]]:
    """
    Evaluate all active workers matching complaint_type, sort by
    (straight-line Haversine distance ASC, active_jobs ASC, worker_id ASC),
    and return up to `limit` (default/max 10).
    """
    top_cap = get_settings().nearby_workers_limit
    effective_limit = min(max(1, limit), top_cap) if limit is not None else top_cap
    return _collect_ranked_eligible_workers(db, report, now=now)[:effective_limit]


def find_nearby_workers(
    db: Session,
    report: PotholeReport,
    *,
    limit: int = 10,
) -> WorkerNearbyResponse:
    """
    Return the Top 10 nearest eligible workers matching complaint_type,
    sorted by straight-line Haversine distance ASC, active workload ASC, worker_id ASC.
    """
    cfg = get_settings()
    complaint_type = (getattr(report, "complaint_type", None) or "POTHOLE").upper()
    top_cap = cfg.nearby_workers_limit
    effective_limit = min(max(1, limit), top_cap)
    all_ranked = _collect_ranked_eligible_workers(db, report)
    ranked = all_ranked[:effective_limit]

    items: List[WorkerNearbyItem] = []
    for idx, (w, dist_km, active_jobs, fresh, age_s) in enumerate(ranked, start=1):
        items.append(
            WorkerNearbyItem(
                id=w.id,
                worker_id=w.worker_id,
                full_name=w.full_name,
                mobile=w.mobile,
                email=w.email,
                area=w.area,
                worker_type=w.worker_type,
                latitude=w.latitude,
                longitude=w.longitude,
                location_updated_at=w.location_updated_at,
                location_accuracy_m=w.location_accuracy_m,
                specialization=w.specialization,
                availability_status=w.availability_status,
                is_active=w.is_active,
                max_workload=w.max_workload,
                created_at=w.created_at,
                updated_at=w.updated_at,
                presence_status=w.presence_status,
                last_seen=w.last_seen,
                rank=idx,
                distance_km=round(dist_km, 2),
                distance_type="straight_line_haversine",
                active_jobs=active_jobs,
                location_fresh=fresh,
                location_age_seconds=age_s,
            )
        )

    message = None
    if not items:
        message = (
            f"No eligible {complaint_type} workers available right now "
            f"(requires an active, online, available {complaint_type} worker with remaining workload capacity "
            f"and GPS updated within {cfg.worker_location_max_age_seconds}s)."
        )

    return WorkerNearbyResponse(
        complaint_id=report.id,
        complaint_type=complaint_type,
        max_workers=top_cap,
        max_location_age_seconds=cfg.worker_location_max_age_seconds,
        distance_note=_DISTANCE_NOTE,
        total_eligible=len(all_ranked),
        message=message,
        workers=items,
    )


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
        "worker_type": worker.worker_type,
        "area": worker.area,
        "availability_status": worker.availability_status.value,
        "active_jobs": active_jobs,
        "total_assigned": total_assigned,
        "total_completed": total_completed,
        "avg_completion_hours": avg_hours,
    }


def get_all_worker_stats(db: Session) -> list:
    workers = db.query(Worker).filter(Worker.is_active == True).all()  # noqa: E712
    return [get_worker_stats(db, w.id) for w in workers]
