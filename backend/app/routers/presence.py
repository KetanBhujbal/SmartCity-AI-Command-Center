"""
Presence router — heartbeat and presence status endpoints.

Endpoints:
  POST /presence/heartbeat          Authenticated user/worker sends heartbeat
  GET  /presence/me                 Get own presence status
  GET  /admin/presence/users        Admin: all users with presence status
  GET  /admin/presence/workers      Admin: all workers with presence + availability

Security:
  - Heartbeat and /me require valid JWT (user or worker)
  - Admin endpoints require ADMIN role
  - Server determines ONLINE/OFFLINE — clients cannot set status directly
  - Backend uses server timestamps only — never trusts client-supplied time
"""
import logging
from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from sqlalchemy import func

from app.database import get_db
from app.models.user import User, PresenceStatus
from app.models.worker import Worker
from app.schemas.presence import (
    HeartbeatResponse,
    PresenceMeResponse,
    PresenceUserItem,
    PresenceWorkerItem,
)
from app.services import presence_service
from app.services.worker_service import _active_job_count
from app.utils.security import get_current_user_or_worker, require_admin

log = logging.getLogger(__name__)

router = APIRouter(tags=["Presence"])


# ── POST /presence/heartbeat ──────────────────────────────────────────────────

@router.post(
    "/presence/heartbeat",
    response_model=HeartbeatResponse,
    summary="Send heartbeat — keep presence ONLINE",
    description=(
        "Called by the Android app every ~25 seconds while active. "
        "The backend records the current **server time** as last_seen — "
        "the client's clock is never trusted. "
        "If no heartbeat is received for 60 seconds, the backend marks the entity OFFLINE."
    ),
)
def heartbeat(
    auth: tuple = Depends(get_current_user_or_worker),
    db: Session = Depends(get_db),
):
    entity, role = auth
    entity_id = entity.id
    role_str = role  # "user" or "worker"

    last_seen = presence_service.record_heartbeat(db, entity_id, role_str)

    # Broadcast presence update to admin WebSocket if transitioning to ONLINE
    event = {
        "type": "presence_update",
        "user_id": str(entity_id),
        "role": role_str,
        "status": "online",
        "availability_status": (
            entity.availability_status.value
            if hasattr(entity, "availability_status") else None
        ),
        "last_seen": last_seen.isoformat(),
    }
    import asyncio
    try:
        loop = asyncio.get_event_loop()
        if loop.is_running():
            asyncio.ensure_future(presence_service.manager.broadcast(event))
    except Exception:
        pass

    return HeartbeatResponse(
        status="online",
        last_seen=last_seen,
        message="Heartbeat recorded",
    )


# ── GET /presence/me ──────────────────────────────────────────────────────────

@router.get(
    "/presence/me",
    response_model=PresenceMeResponse,
    summary="Get own presence status",
)
def presence_me(
    auth: tuple = Depends(get_current_user_or_worker),
    db: Session = Depends(get_db),
):
    """Return the calling user's/worker's current presence status."""
    entity, role = auth
    return PresenceMeResponse(
        entity_id=str(entity.id),
        role=role,
        presence_status=entity.presence_status.value,
        availability_status=(
            entity.availability_status.value
            if hasattr(entity, "availability_status") else None
        ),
        last_seen=entity.last_seen,
    )


# ── GET /admin/presence/users ──────────────────────────────────────────────────

@router.get(
    "/admin/presence/users",
    response_model=List[PresenceUserItem],
    summary="Admin: all users with presence status",
)
def admin_presence_users(
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    """Admin-only: return all users with their current online/offline status."""
    users = db.query(User).order_by(User.created_at.desc()).all()
    return [
        PresenceUserItem(
            id=str(u.id),
            full_name=u.full_name,
            email=u.email,
            role=u.role.value,
            presence_status=u.presence_status.value,
            last_seen=u.last_seen,
            is_active=u.is_active,
        )
        for u in users
    ]


# ── GET /admin/presence/workers ────────────────────────────────────────────────

@router.get(
    "/admin/presence/workers",
    response_model=List[PresenceWorkerItem],
    summary="Admin: all workers with presence and availability status",
)
def admin_presence_workers(
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    """Admin-only: return all workers with presence + availability status + active job count."""
    workers = db.query(Worker).order_by(Worker.created_at.desc()).all()
    result = []
    for w in workers:
        active = _active_job_count(db, w.id)
        result.append(PresenceWorkerItem(
            id=str(w.id),
            worker_id=w.worker_id,
            full_name=w.full_name,
            email=w.email,
            area=w.area,
            presence_status=w.presence_status.value,
            availability_status=w.availability_status.value,
            last_seen=w.last_seen,
            is_active=w.is_active,
            active_jobs=active,
        ))
    return result
