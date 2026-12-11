"""
Assignment service — business logic for pothole complaint assignments.

Status flows:
  Complaint: pending → verified → assigned → in_progress → completed_by_worker → resolved
  Assignment: assigned → in_progress → completed_by_worker → resolved
                                                             ↓ (rejected)
                                                          in_progress

Reassignment:
  Old assignment: is_current=False, status=reassigned
  New assignment: is_current=True, status=assigned
"""
import logging
import threading
import uuid
from contextlib import nullcontext
from datetime import datetime, timezone
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.pothole_report import PotholeReport, ReportStatus
from app.models.user import User, UserRole
from app.models.worker import Worker, AvailabilityStatus
from app.models.worker_assignment import WorkerAssignment, AssignmentStatus
from app.models.status_history import StatusHistory
from app.services.worker_service import (
    evaluate_worker_for_complaint,
    get_ranked_eligible_workers,
    refresh_worker_availability,
)
from app.utils.storage import save_image_from_bytes
import app.services.notification_service as ns

log = logging.getLogger(__name__)
_SQLITE_ASSIGN_LOCK = threading.Lock()


def _get_admin_id(db: Session) -> Optional[uuid.UUID]:
    """Return the primary admin user ID for admin-targeted notifications."""
    admin = db.query(User).filter(User.role == UserRole.admin).first()
    return admin.id if admin else None


# ── Helpers ───────────────────────────────────────────────────────────────────

def _get_report(db: Session, report_id: uuid.UUID, lock: bool = False) -> PotholeReport:
    q = db.query(PotholeReport).filter(PotholeReport.id == report_id)
    if lock:
        q = q.with_for_update()
    r = q.first()
    if not r:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found")
    return r


def _get_assignment(db: Session, assignment_id: uuid.UUID) -> WorkerAssignment:
    a = db.query(WorkerAssignment).filter(WorkerAssignment.id == assignment_id).first()
    if not a:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Assignment not found")
    return a


def _get_worker(db: Session, worker_pk: uuid.UUID, lock: bool = False) -> Worker:
    q = db.query(Worker).filter(Worker.id == worker_pk)
    if lock:
        q = q.with_for_update()
    w = q.first()
    if not w:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Worker not found")
    if not w.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Worker account is inactive.",
        )
    return w


def _add_status_history(
    db: Session,
    report: PotholeReport,
    from_status: ReportStatus,
    to_status: ReportStatus,
    changed_by_id: Optional[uuid.UUID],
    reason: Optional[str] = None,
) -> None:
    history = StatusHistory(
        report_id=report.id,
        from_status=from_status.value,
        to_status=to_status.value,
        reason=reason,
        changed_by=changed_by_id,
        changed_at=datetime.now(timezone.utc),
    )
    db.add(history)


# ── Assign ────────────────────────────────────────────────────────────────────

def assign_worker(
    db: Session,
    report_id: uuid.UUID,
    worker_pk: uuid.UUID,
    admin_id: uuid.UUID,
    note: Optional[str] = None,
    radius_km: Optional[float] = None,
    *,
    is_reassign: bool = False,
) -> WorkerAssignment:
    """
    Assign or reassign a worker to a complaint with strict server-side enforcement
    of specialization, availability/workload, GPS freshness, and current Top 10 ranking.
    """
    del radius_km  # Legacy param ignored; server enforces Top 10 nearest eligible workers.
    cfg = get_settings()
    top_cap = cfg.nearby_workers_limit
    is_sqlite = bool(db.bind and db.bind.dialect.name == "sqlite")
    guard = _SQLITE_ASSIGN_LOCK if is_sqlite else nullcontext()

    with guard:
        report = _get_report(db, report_id, lock=not is_sqlite)
        worker = _get_worker(db, worker_pk, lock=not is_sqlite)

        allowed_statuses = (ReportStatus.verified, ReportStatus.assigned) if is_reassign else (ReportStatus.verified,)
        if report.status not in allowed_statuses:
            if report.status == ReportStatus.assigned and not is_reassign:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Complaint is already assigned. Use the reassign endpoint to change workers.",
                )
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Cannot assign: report status is '{report.status.value}'. Must be 'verified'.",
            )

        existing = (
            db.query(WorkerAssignment)
            .filter(WorkerAssignment.complaint_id == report_id, WorkerAssignment.is_current == True)
            .first()
        )
        if existing and existing.worker_id == worker_pk:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Complaint is already assigned to this worker.",
            )
        if existing and not is_reassign:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Complaint already has an active worker assignment.",
            )

        eligible, reason, dist_km, _, _, _ = evaluate_worker_for_complaint(
            db,
            worker,
            report,
        )
        if not eligible:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=reason or "Worker is not eligible for this assignment.",
            )

        ranked_top_n = get_ranked_eligible_workers(db, report, limit=top_cap)
        top_n_ids = {item[0].id for item in ranked_top_n}
        if worker.id not in top_n_ids:
            complaint_type = (getattr(report, "complaint_type", None) or "POTHOLE").upper()
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"Selected worker {worker.worker_id} is outside the current Top {top_cap} "
                    f"nearest eligible {complaint_type} workers. Refresh the worker list and select from the Top {top_cap}."
                ),
            )

        old_worker_id = None
        if existing:
            old_worker_id = existing.worker_id
            existing.is_current = False
            existing.status = AssignmentStatus.reassigned
            db.flush()
            refresh_worker_availability(db, old_worker_id, commit=False)

        assignment = WorkerAssignment(
            complaint_id=report_id,
            worker_id=worker_pk,
            assigned_by=admin_id,
            assigned_at=datetime.now(timezone.utc),
            status=AssignmentStatus.assigned,
            is_current=True,
            completion_notes=note,
        )
        db.add(assignment)

        old_status = report.status
        report.status = ReportStatus.assigned
        report.updated_at = datetime.now(timezone.utc)
        _add_status_history(
            db,
            report,
            old_status,
            ReportStatus.assigned,
            admin_id,
            reason=(
                f"Assigned to worker {worker.worker_id} "
                f"({worker.worker_type}, {dist_km:.2f} km Haversine)"
            ),
        )

        db.flush()
        refresh_worker_availability(db, worker_pk, commit=False)
        db.commit()
        db.refresh(assignment)

    # ── Notifications (after commit — never block the assignment) ─────────────
    try:
        report_for_notif = db.query(PotholeReport).filter(PotholeReport.id == report_id).first()
        if report_for_notif and report_for_notif.user_id:
            # Was this a reassignment? existing != None means old worker was displaced
            if existing:
                # Notify old worker of reassignment
                ns.notify_worker_reassigned(
                    db,
                    worker_id=old_worker_id,
                    complaint_id=report_id,
                    assignment_id=assignment.id,
                )
            # Notify new worker of assignment
            ns.notify_worker_new_assignment(
                db,
                worker_id=worker_pk,
                complaint_id=report_id,
                assignment_id=assignment.id,
                severity=report_for_notif.severity.value,
                priority=report_for_notif.priority.value,
                address=report_for_notif.address,
                complaint_type=getattr(report_for_notif, "complaint_type", "POTHOLE"),
                waste_category=getattr(report_for_notif, "waste_category", None),
            )
            # Notify the complaint owner
            ns.notify_user_worker_assigned(
                db,
                user_id=report_for_notif.user_id,
                complaint_id=report_id,
                assignment_id=assignment.id,
                worker_name=worker.full_name,
                complaint_type=getattr(report_for_notif, "complaint_type", "POTHOLE"),
                waste_category=getattr(report_for_notif, "waste_category", None),
            )
    except Exception as exc:
        log.warning("Notification dispatch failed in assign_worker: %s", exc)

    return assignment


# ── Reassign ──────────────────────────────────────────────────────────────────

def reassign_worker(
    db: Session,
    report_id: uuid.UUID,
    new_worker_pk: uuid.UUID,
    admin_id: uuid.UUID,
    reason: Optional[str] = None,
    radius_km: Optional[float] = None,
) -> WorkerAssignment:
    """Reassign a complaint to a different eligible Top 10 worker. Preserves assignment history."""
    del radius_km
    return assign_worker(
        db,
        report_id,
        new_worker_pk,
        admin_id,
        note=reason,
        is_reassign=True,
    )


# ── Start work ────────────────────────────────────────────────────────────────

def start_work(
    db: Session,
    assignment_id: uuid.UUID,
    worker_pk: uuid.UUID,
) -> WorkerAssignment:
    """Worker starts work on an assigned complaint."""
    assignment = _get_assignment(db, assignment_id)

    # Verify this assignment belongs to this worker
    if assignment.worker_id != worker_pk:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not your assignment")

    if assignment.status != AssignmentStatus.assigned:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot start: assignment status is '{assignment.status.value}'",
        )

    assignment.status = AssignmentStatus.in_progress
    assignment.started_at = datetime.now(timezone.utc)

    # Update report status
    report = _get_report(db, assignment.complaint_id)
    old_status = report.status
    report.status = ReportStatus.in_progress
    report.updated_at = datetime.now(timezone.utc)
    # NOTE: changed_by is None because workers are not in the users table.
    # The worker identity is captured in the reason string.
    _add_status_history(db, report, old_status, ReportStatus.in_progress, None,
                        reason=f"Worker started repair work (worker_id={worker_pk})")

    db.commit()
    db.refresh(assignment)

    # ── Notifications ─────────────────────────────────────────────────────────
    try:
        report_for_notif = db.query(PotholeReport).filter(PotholeReport.id == assignment.complaint_id).first()
        if report_for_notif and report_for_notif.user_id:
            ns.notify_user_repair_started(
                db,
                user_id=report_for_notif.user_id,
                complaint_id=assignment.complaint_id,
                assignment_id=assignment_id,
            )
    except Exception as exc:
        log.warning("Notification dispatch failed in start_work: %s", exc)

    return assignment


# ── Complete work ─────────────────────────────────────────────────────────────

async def complete_work(
    db: Session,
    assignment_id: uuid.UUID,
    worker_pk: uuid.UUID,
    completion_notes: Optional[str] = None,
    after_image_bytes: Optional[bytes] = None,
    after_image_content_type: str = "image/jpeg",
    after_image_filename: str = "after_repair.jpg",
) -> WorkerAssignment:
    """Worker marks a complaint as completed with optional after-image upload."""
    from app.config import get_settings
    settings = get_settings()

    assignment = _get_assignment(db, assignment_id)

    if assignment.worker_id != worker_pk:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not your assignment")

    if assignment.status != AssignmentStatus.in_progress:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot complete: assignment status is '{assignment.status.value}'",
        )

    if settings.require_after_image and not after_image_bytes:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="After-repair image is required to mark work as complete.",
        )

    # Save after image if provided
    after_image_url = None
    if after_image_bytes:
        after_image_url, _, _ = await save_image_from_bytes(
            after_image_bytes, after_image_content_type, after_image_filename
        )

    assignment.status = AssignmentStatus.completed_by_worker
    assignment.completed_at = datetime.now(timezone.utc)
    assignment.completion_notes = completion_notes
    assignment.after_image_url = after_image_url

    # Update report status
    report = _get_report(db, assignment.complaint_id)
    old_status = report.status
    report.status = ReportStatus.completed_by_worker
    report.updated_at = datetime.now(timezone.utc)
    # NOTE: changed_by is None — workers are not in the users table.
    _add_status_history(db, report, old_status, ReportStatus.completed_by_worker, None,
                        reason=f"Worker marked as completed — awaiting admin verification (worker_id={worker_pk})")

    db.commit()
    db.refresh(assignment)

    # ── Notifications ─────────────────────────────────────────────────────────
    try:
        report_for_notif = db.query(PotholeReport).filter(PotholeReport.id == assignment.complaint_id).first()
        if report_for_notif and report_for_notif.user_id:
            ns.notify_user_repair_completed(
                db,
                user_id=report_for_notif.user_id,
                complaint_id=assignment.complaint_id,
                assignment_id=assignment_id,
                complaint_type=getattr(report_for_notif, "complaint_type", "POTHOLE"),
                waste_category=getattr(report_for_notif, "waste_category", None),
            )
        # Notify admin to verify
        admin_id = _get_admin_id(db)
        if admin_id:
            worker_obj = db.query(Worker).filter(Worker.id == worker_pk).first()
            worker_name = worker_obj.full_name if worker_obj else "Unknown"
            ns.notify_admin_repair_completed(
                db,
                admin_user_id=admin_id,
                complaint_id=assignment.complaint_id,
                assignment_id=assignment_id,
                worker_name=worker_name,
            )
    except Exception as exc:
        log.warning("Notification dispatch failed in complete_work: %s", exc)

    return assignment


# ── Approve completion ────────────────────────────────────────────────────────

def approve_completion(
    db: Session,
    assignment_id: uuid.UUID,
    admin_id: uuid.UUID,
) -> WorkerAssignment:
    """Admin approves worker's completion → status = RESOLVED."""
    assignment = _get_assignment(db, assignment_id)

    if assignment.status != AssignmentStatus.completed_by_worker:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot approve: assignment status is '{assignment.status.value}'",
        )

    assignment.status = AssignmentStatus.resolved
    assignment.is_current = False  # Archived — complaint is fully resolved

    # Update report status
    report = _get_report(db, assignment.complaint_id)
    old_status = report.status
    report.status = ReportStatus.resolved
    report.updated_at = datetime.now(timezone.utc)
    _add_status_history(db, report, old_status, ReportStatus.resolved, admin_id,
                        reason="Admin verified repair — complaint resolved")

    db.commit()

    # Worker now has one less active job → may become AVAILABLE
    refresh_worker_availability(db, assignment.worker_id)
    db.refresh(assignment)

    # ── Notifications ─────────────────────────────────────────────────────────
    try:
        report_for_notif = db.query(PotholeReport).filter(PotholeReport.id == assignment.complaint_id).first()
        if report_for_notif and report_for_notif.user_id:
            ns.notify_user_complaint_resolved(
                db,
                user_id=report_for_notif.user_id,
                complaint_id=assignment.complaint_id,
                assignment_id=assignment_id,
                complaint_type=getattr(report_for_notif, "complaint_type", "POTHOLE"),
                waste_category=getattr(report_for_notif, "waste_category", None),
            )
        ns.notify_worker_admin_verified(
            db,
            worker_id=assignment.worker_id,
            complaint_id=assignment.complaint_id,
            assignment_id=assignment_id,
        )
    except Exception as exc:
        log.warning("Notification dispatch failed in approve_completion: %s", exc)

    return assignment


# ── Reject completion ─────────────────────────────────────────────────────────

def reject_completion(
    db: Session,
    assignment_id: uuid.UUID,
    admin_id: uuid.UUID,
    reason: str,
) -> WorkerAssignment:
    """Admin rejects worker's completion → rework needed, back to IN_PROGRESS."""
    assignment = _get_assignment(db, assignment_id)

    if assignment.status != AssignmentStatus.completed_by_worker:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot reject: assignment status is '{assignment.status.value}'",
        )

    assignment.status = AssignmentStatus.in_progress
    assignment.rejection_reason = reason
    assignment.completed_at = None  # Reset completion

    # Update report status back
    report = _get_report(db, assignment.complaint_id)
    old_status = report.status
    report.status = ReportStatus.in_progress
    report.updated_at = datetime.now(timezone.utc)
    _add_status_history(db, report, old_status, ReportStatus.in_progress, admin_id,
                        reason=f"Rework required: {reason}")

    db.commit()
    db.refresh(assignment)

    # ── Notifications ─────────────────────────────────────────────────────────
    try:
        report_for_notif = db.query(PotholeReport).filter(PotholeReport.id == assignment.complaint_id).first()
        # Notify worker
        ns.notify_worker_rework_required(
            db,
            worker_id=assignment.worker_id,
            complaint_id=assignment.complaint_id,
            assignment_id=assignment_id,
            reason=reason,
        )
        # Notify user
        if report_for_notif and report_for_notif.user_id:
            ns.notify_user_rework_required(
                db,
                user_id=report_for_notif.user_id,
                complaint_id=assignment.complaint_id,
                assignment_id=assignment_id,
                reason=reason,
            )
    except Exception as exc:
        log.warning("Notification dispatch failed in reject_completion: %s", exc)

    return assignment


# ── Get worker's assignments ──────────────────────────────────────────────────

def get_my_assignments(db: Session, worker_pk: uuid.UUID) -> list:
    """Return all current assignments for a worker with report details."""
    assignments = (
        db.query(WorkerAssignment)
        .filter(
            WorkerAssignment.worker_id == worker_pk,
            WorkerAssignment.is_current == True,
        )
        .order_by(WorkerAssignment.assigned_at.desc())
        .all()
    )

    result = []
    for a in assignments:
        report = db.query(PotholeReport).filter(PotholeReport.id == a.complaint_id).first()
        result.append({
            "assignment_id": str(a.id),
            "complaint_id": str(a.complaint_id),
            "assigned_at": a.assigned_at.isoformat(),
            "started_at": a.started_at.isoformat() if a.started_at else None,
            "completed_at": a.completed_at.isoformat() if a.completed_at else None,
            "status": a.status.value,
            "completion_notes": a.completion_notes,
            "after_image_url": a.after_image_url,
            "rejection_reason": a.rejection_reason,
            # Report info
            "report": {
                "id": str(report.id),
                "complaint_type": getattr(report, "complaint_type", "POTHOLE") or "POTHOLE",
                "waste_category": getattr(report, "waste_category", None),
                "waste_confidence": getattr(report, "waste_confidence", None),
                "image_url": report.image_url,
                "severity": report.severity.value,
                "priority": report.priority.value,
                "latitude": report.latitude,
                "longitude": report.longitude,
                "address": report.address,
                "confidence": report.confidence,
                "status": report.status.value,
                "created_at": report.created_at.isoformat(),
            } if report else None,
        })

    return result


def _worker_measurement_text(report) -> str:
    """Plain-language size, depth, and severity summary (or waste category details)."""
    if (getattr(report, "complaint_type", "POTHOLE") or "POTHOLE").upper() == "WASTE":
        lines = [f"Waste Category: {report.waste_category or 'Unknown'}"]
        if report.waste_confidence is not None:
            lines.append(f"AI Confidence: {report.waste_confidence * 100:.1f}%")
        if getattr(report, "waste_manual_override", False):
            lines.append("Category confirmed/adjusted manually by reporter.")
        return "\n".join(lines)

    lines = []
    if report.length_cm and report.width_cm:
        lines.append(
            f"Size: {report.length_cm} cm × {report.width_cm} cm"
            + (f" ({report.area_cm2} cm²)" if report.area_cm2 else "")
        )
    elif report.length_px and report.width_px:
        lines.append(
            f"Size: {int(report.length_px)} × {int(report.width_px)} px. Not a centimetre measurement."
        )
    else:
        lines.append("Size: unknown.")
    lines.append(report.depth_note or "Depth: Unknown / Requires Additional Measurement.")
    if report.combined_severity:
        lines.append(f"Severity: {report.combined_severity}")
    if report.priority_score is not None and report.priority_category:
        lines.append(f"Priority: {report.priority_score:.0f}/100 {report.priority_category}")
    for factor in report.severity_factors or []:
        lines.append(f"{factor.get('factor')}: {factor.get('value')} ({factor.get('effect')})")
    for warning in report.measurement_warnings or []:
        lines.append(f"Warning: {warning}")
    return "\n".join(lines)


def get_assignment_detail(db: Session, assignment_id: uuid.UUID, worker_pk: uuid.UUID) -> dict:
    """Return full assignment detail for a worker (their own assignment only)."""
    assignment = _get_assignment(db, assignment_id)

    if assignment.worker_id != worker_pk:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not your assignment")

    report = _get_report(db, assignment.complaint_id)

    # Reporter info (minimal — just name and phone for contact)
    reporter_info = None
    if report.user_id:
        from app.models.user import User
        user = db.query(User).filter(User.id == report.user_id).first()
        if user:
            reporter_info = {
                "name": user.full_name,
                "phone": user.phone,
            }

    return {
        "assignment_id": str(assignment.id),
        "complaint_id": str(report.id),
        "assigned_at": assignment.assigned_at.isoformat(),
        "started_at": assignment.started_at.isoformat() if assignment.started_at else None,
        "completed_at": assignment.completed_at.isoformat() if assignment.completed_at else None,
        "status": assignment.status.value,
        "completion_notes": assignment.completion_notes,
        "after_image_url": assignment.after_image_url,
        "rejection_reason": assignment.rejection_reason,
        "report": {
            "id": str(report.id),
            "complaint_type": getattr(report, "complaint_type", "POTHOLE") or "POTHOLE",
            "waste_category": getattr(report, "waste_category", None),
            "waste_confidence": getattr(report, "waste_confidence", None),
            "waste_manual_override": bool(getattr(report, "waste_manual_override", False)),
            "image_url": report.image_url,
            "top_view_image_url": report.top_view_image_path,
            "side_view_image_url": report.side_view_image_path,
            "extra_image_urls": [
                image.image_url for image in (report.images or [])
                if image.view_role == "extra"
            ],
            "severity": report.severity.value,
            "priority": report.priority.value,
            "combined_severity": report.combined_severity,
            "priority_score": report.priority_score,
            "priority_category": report.priority_category,
            "latitude": report.latitude,
            "longitude": report.longitude,
            "address": report.address,
            "confidence": report.confidence,
            "notes": report.notes,
            "status": report.status.value,
            "created_at": report.created_at.isoformat(),
            "length_cm": report.length_cm,
            "width_cm": report.width_cm,
            "area_cm2": report.area_cm2,
            "length_px": report.length_px,
            "width_px": report.width_px,
            "measurement_unit": report.measurement_unit,
            "measurement_confidence": report.measurement_confidence,
            "depth_cm": report.depth_cm,
            "depth_note": report.depth_note or "Unknown / Requires Additional Measurement",
            "measurement_summary": _worker_measurement_text(report),
        },
        "reporter": reporter_info,
    }
