"""
Notification REST API router.

All endpoints derive the authenticated entity's identity from the JWT token.
Clients NEVER supply their own user_id or worker_id.

Endpoints:
  GET  /notifications/            — list own notifications (paginated)
  GET  /notifications/unread-count — unread count
  PATCH /notifications/{id}/read  — mark one as read
  PATCH /notifications/read-all   — mark all as read
  DELETE /notifications/{id}      — delete one
  POST /notifications/device-token — register/update FCM device token
"""
import uuid
import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.models.device_token import AppType, DeviceType
from app.models.notification import Notification, NotificationType
from app.services import notification_service as ns
from app.utils.security import decode_token

log = logging.getLogger(__name__)
router = APIRouter(prefix="/notifications", tags=["notifications"])


# ── Dependency: DB session ────────────────────────────────────────────────────

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# ── Dependency: authenticated entity from JWT ─────────────────────────────────

class AuthEntity:
    def __init__(self, entity_id: uuid.UUID, role: str):
        self.entity_id = entity_id
        self.role = role  # "user", "admin", "worker"


def get_current_entity(
    authorization: str = None,
    db: Session = Depends(get_db),
) -> AuthEntity:
    """Extract entity identity from Authorization header JWT."""
    from fastapi import Request
    raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Use auth_entity dependency")


from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

_bearer = HTTPBearer(auto_error=True)


def auth_entity(
    credentials: HTTPAuthorizationCredentials = Depends(_bearer),
) -> AuthEntity:
    token = credentials.credentials
    payload = decode_token(token)
    if payload is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired token")

    role = payload.get("role", "user")
    sub  = payload.get("sub")
    if not sub:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token missing subject")

    try:
        entity_id = uuid.UUID(sub)
    except ValueError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid subject in token")

    return AuthEntity(entity_id=entity_id, role=role)


# ── Schemas ───────────────────────────────────────────────────────────────────

class NotificationOut(BaseModel):
    id: str
    notification_type: str
    title: str
    message: str
    complaint_id: Optional[str] = None
    assignment_id: Optional[str] = None
    is_read: bool
    created_at: str
    read_at: Optional[str] = None
    metadata: Optional[dict] = None
    push_status: Optional[str] = None
    push_accepted: int = 0
    push_failed: int = 0
    push_detail: Optional[str] = None

    @classmethod
    def from_orm(cls, n: Notification) -> "NotificationOut":
        return cls(
            id=str(n.id),
            notification_type=n.notification_type.value,
            title=n.title,
            message=n.message,
            complaint_id=str(n.complaint_id) if n.complaint_id else None,
            assignment_id=str(n.assignment_id) if n.assignment_id else None,
            is_read=n.is_read,
            created_at=n.created_at.isoformat(),
            read_at=n.read_at.isoformat() if n.read_at else None,
            metadata=n.extra_data,
            push_status=n.push_status,
            push_accepted=n.push_accepted or 0,
            push_failed=n.push_failed or 0,
            push_detail=n.push_detail,
        )


class UnreadCountOut(BaseModel):
    count: int


class DeviceTokenIn(BaseModel):
    device_token: str = Field(..., min_length=10)
    device_type: str = Field(default="android")
    app_type: str = Field(..., description="'user' or 'worker'")


# ── Endpoints ─────────────────────────────────────────────────────────────────

@router.get("/", response_model=list[NotificationOut])
def list_notifications(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    unread_only: bool = Query(default=False),
    entity: AuthEntity = Depends(auth_entity),
    db: Session = Depends(get_db),
):
    """Return the authenticated entity's own notifications."""
    notifications = ns.get_notifications(db, entity.entity_id, entity.role, skip, limit)
    if unread_only:
        notifications = [n for n in notifications if not n.is_read]
    return [NotificationOut.from_orm(n) for n in notifications]


@router.get("/unread-count", response_model=UnreadCountOut)
def unread_count(
    entity: AuthEntity = Depends(auth_entity),
    db: Session = Depends(get_db),
):
    """Return the number of unread notifications."""
    count = ns.get_unread_count(db, entity.entity_id, entity.role)
    return UnreadCountOut(count=count)


@router.patch("/{notification_id}/read", response_model=NotificationOut)
def mark_one_read(
    notification_id: str,
    entity: AuthEntity = Depends(auth_entity),
    db: Session = Depends(get_db),
):
    """Mark a single notification as read (only if owned by the caller)."""
    try:
        nid = uuid.UUID(notification_id)
    except ValueError:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid notification ID")

    notif = ns.mark_as_read(db, nid, entity.entity_id, entity.role)
    if notif is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Notification not found or does not belong to you",
        )
    return NotificationOut.from_orm(notif)


@router.patch("/read-all")
def mark_all_read(
    entity: AuthEntity = Depends(auth_entity),
    db: Session = Depends(get_db),
):
    """Mark all own notifications as read."""
    count = ns.mark_all_read(db, entity.entity_id, entity.role)
    return {"updated": count}


@router.delete("/device-token")
def unregister_device_token(
    device_token: Optional[str] = Query(default=None),
    entity: AuthEntity = Depends(auth_entity),
    db: Session = Depends(get_db),
):
    """Deactivate this device, or every device for the signed-in account."""
    token = device_token.strip() if device_token else None
    if entity.role == "worker":
        ns.deactivate_tokens(db, worker_id=entity.entity_id, token=token or None)
    else:
        ns.deactivate_tokens(db, user_id=entity.entity_id, token=token or None)
    return {"status": "deactivated"}


@router.delete("/{notification_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_notification(
    notification_id: str,
    entity: AuthEntity = Depends(auth_entity),
    db: Session = Depends(get_db),
):
    """Delete a single notification (only if owned by the caller)."""
    try:
        nid = uuid.UUID(notification_id)
    except ValueError:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid notification ID")

    success = ns.delete_notification(db, nid, entity.entity_id, entity.role)
    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Notification not found or does not belong to you",
        )


@router.post("/device-token", status_code=status.HTTP_201_CREATED)
def register_device_token(
    body: DeviceTokenIn,
    entity: AuthEntity = Depends(auth_entity),
    db: Session = Depends(get_db),
):
    """Register or update an FCM device token for push notifications."""
    try:
        app_type = AppType(body.app_type.lower())
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid app_type '{body.app_type}'. Must be 'user' or 'worker'.",
        )

    try:
        device_type_enum = DeviceType(body.device_type.lower())
    except ValueError:
        device_type_enum = DeviceType.android

    user_id   = entity.entity_id if entity.role != "worker" else None
    worker_id = entity.entity_id if entity.role == "worker"  else None

    if entity.role == "worker" and app_type != AppType.worker:
        raise HTTPException(status_code=400, detail="Workers can only register a worker app token.")
    if entity.role != "worker" and app_type != AppType.user:
        raise HTTPException(status_code=400, detail="Users can only register a user app token.")

    ns.register_device_token(
        db,
        token=body.device_token,
        app_type=app_type,
        device_type=device_type_enum,
        user_id=user_id,
        worker_id=worker_id,
    )
    return {"status": "registered"}
