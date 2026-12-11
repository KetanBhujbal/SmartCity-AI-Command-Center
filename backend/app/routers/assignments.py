"""
Assignments router — admin assignment management + worker assignment actions.

Admin endpoints (require admin JWT):
  POST   /api/v1/assignments/                          Assign worker to complaint
  POST   /api/v1/assignments/reassign/{report_id}      Reassign complaint to different worker
  PATCH  /api/v1/assignments/{id}/approve              Admin approves worker completion
  PATCH  /api/v1/assignments/{id}/reject               Admin rejects worker completion (rework)

Worker endpoints (require worker JWT):
  GET    /api/v1/assignments/my                        Get my assigned complaints
  GET    /api/v1/assignments/{id}/detail               Get full assignment detail
  PATCH  /api/v1/assignments/{id}/start                Start work (Assigned → In Progress)
  POST   /api/v1/assignments/{id}/complete             Complete with optional after-image + notes
"""
import uuid
from typing import Optional

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Path,
    Query,
    UploadFile,
    status,
)
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.user import User
from app.models.worker import Worker
from app.schemas.assignment import AssignRequest, ReassignRequest, RejectRequest
from app.services import assignment_service
from app.utils.security import require_admin, require_worker

router = APIRouter(prefix="/assignments", tags=["Assignments"])


# ── Admin: Assign ─────────────────────────────────────────────────────────────

@router.post(
    "/",
    status_code=status.HTTP_201_CREATED,
    summary="Assign worker to complaint (admin only)",
)
def assign_worker(
    payload: AssignRequest,
    db: Session = Depends(get_db),
    current_admin: User = Depends(require_admin),
):
    """Assign a verified complaint to an eligible worker within the current Top 10 nearest workers."""
    assignment = assignment_service.assign_worker(
        db,
        report_id=payload.complaint_id,
        worker_pk=payload.worker_id,
        admin_id=current_admin.id,
        note=payload.note,
    )
    return {
        "message": "Worker assigned successfully",
        "assignment_id": str(assignment.id),
        "complaint_id": str(assignment.complaint_id),
        "worker_id": str(assignment.worker_id),
        "status": assignment.status.value,
        "assigned_at": assignment.assigned_at.isoformat(),
    }


# ── Admin: Reassign ───────────────────────────────────────────────────────────

@router.post(
    "/reassign/{report_id}",
    summary="Reassign complaint to a different worker (admin only)",
)
def reassign_worker(
    report_id: uuid.UUID = Path(..., description="Report UUID to reassign"),
    payload: ReassignRequest = ...,
    db: Session = Depends(get_db),
    current_admin: User = Depends(require_admin),
):
    """Reassign a complaint to an eligible Top 10 worker. Old assignment is preserved as history."""
    assignment = assignment_service.reassign_worker(
        db,
        report_id=report_id,
        new_worker_pk=payload.new_worker_id,
        admin_id=current_admin.id,
        reason=payload.reason,
    )
    return {
        "message": "Complaint reassigned successfully",
        "assignment_id": str(assignment.id),
        "complaint_id": str(assignment.complaint_id),
        "new_worker_id": str(assignment.worker_id),
        "status": assignment.status.value,
    }


# ── Admin: Approve completion ─────────────────────────────────────────────────

@router.patch(
    "/{assignment_id}/approve",
    summary="Approve worker completion → Resolved (admin only)",
)
def approve_completion(
    assignment_id: uuid.UUID = Path(...),
    db: Session = Depends(get_db),
    current_admin: User = Depends(require_admin),
):
    """Admin approves the worker's repair. Status changes to RESOLVED."""
    assignment = assignment_service.approve_completion(db, assignment_id, current_admin.id)
    return {
        "message": "Repair approved. Complaint resolved.",
        "assignment_id": str(assignment.id),
        "complaint_id": str(assignment.complaint_id),
        "status": assignment.status.value,
    }


# ── Admin: Reject completion ──────────────────────────────────────────────────

@router.patch(
    "/{assignment_id}/reject",
    summary="Reject worker completion — request rework (admin only)",
)
def reject_completion(
    assignment_id: uuid.UUID = Path(...),
    payload: RejectRequest = ...,
    db: Session = Depends(get_db),
    current_admin: User = Depends(require_admin),
):
    """Admin rejects the completion. Worker must rework."""
    assignment = assignment_service.reject_completion(
        db, assignment_id, current_admin.id, payload.reason
    )
    return {
        "message": "Completion rejected. Rework requested.",
        "assignment_id": str(assignment.id),
        "status": assignment.status.value,
        "rejection_reason": assignment.rejection_reason,
    }


# ── Worker: Get my assignments ────────────────────────────────────────────────

@router.get(
    "/my",
    summary="Get my assigned complaints (worker only)",
)
def my_assignments(
    current_worker: Worker = Depends(require_worker),
    db: Session = Depends(get_db),
):
    """Return all active assignments for the logged-in worker."""
    return assignment_service.get_my_assignments(db, current_worker.id)


# ── Worker: Get assignment detail ─────────────────────────────────────────────

@router.get(
    "/{assignment_id}/detail",
    summary="Get full assignment detail (worker only)",
)
def assignment_detail(
    assignment_id: uuid.UUID = Path(...),
    current_worker: Worker = Depends(require_worker),
    db: Session = Depends(get_db),
):
    """Return complete assignment and report info for a worker's assignment."""
    return assignment_service.get_assignment_detail(db, assignment_id, current_worker.id)


# ── Worker: Start work ────────────────────────────────────────────────────────

@router.patch(
    "/{assignment_id}/start",
    summary="Start work on assignment (worker only)",
)
def start_work(
    assignment_id: uuid.UUID = Path(...),
    current_worker: Worker = Depends(require_worker),
    db: Session = Depends(get_db),
):
    """Worker starts repair — status changes from ASSIGNED to IN_PROGRESS."""
    assignment = assignment_service.start_work(db, assignment_id, current_worker.id)
    return {
        "message": "Work started.",
        "assignment_id": str(assignment.id),
        "status": assignment.status.value,
        "started_at": assignment.started_at.isoformat(),
    }


# ── Worker: Complete work ─────────────────────────────────────────────────────

@router.post(
    "/{assignment_id}/complete",
    summary="Mark assignment as completed (worker only)",
    description="Submit completion with optional after-repair image and notes.",
)
async def complete_work(
    assignment_id: uuid.UUID = Path(...),
    completion_notes: Optional[str] = Form(None, description="Worker's repair notes"),
    after_image: Optional[UploadFile] = File(None, description="After-repair photo (optional)"),
    current_worker: Worker = Depends(require_worker),
    db: Session = Depends(get_db),
):
    """Worker marks job as done. Optionally uploads after-repair image."""
    after_bytes = None
    content_type = "image/jpeg"
    filename = "after_repair.jpg"

    if after_image:
        after_bytes = await after_image.read()
        content_type = after_image.content_type or "image/jpeg"
        filename = after_image.filename or "after_repair.jpg"

    assignment = await assignment_service.complete_work(
        db,
        assignment_id=assignment_id,
        worker_pk=current_worker.id,
        completion_notes=completion_notes,
        after_image_bytes=after_bytes,
        after_image_content_type=content_type,
        after_image_filename=filename,
    )

    return {
        "message": "Work marked as completed. Awaiting admin verification.",
        "assignment_id": str(assignment.id),
        "status": assignment.status.value,
        "completed_at": assignment.completed_at.isoformat(),
        "after_image_url": assignment.after_image_url,
    }
