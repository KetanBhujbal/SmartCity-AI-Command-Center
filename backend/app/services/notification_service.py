"""
Notification service — the single source of truth for creating, delivering,
and querying notifications.

Architecture:
  1. create_notification()  → writes to DB (idempotent via unique constraints)
  2. dispatch()             → fire-and-forget real-time + push delivery
  3. send_realtime()        → sends JSON via WebSocket if recipient is connected
  4. send_push()            → sends FCM push notification (fails silently)

Event helper functions (one per notification type) are at the bottom of this file.
They are imported by assignment_service and report_service.

FCM Notes:
  - Uses the FCM HTTP v1 API with a service-account JSON file on the server.
  - The legacy FIREBASE_SERVER_KEY API is not used.
  - A stored notification is kept even when push is skipped or FCM rejects it.
  - push_status "accepted" means FCM accepted the message. It is not device delivery.
"""
import asyncio
import logging
import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.device_token import DeviceToken, AppType
from app.models.notification import Notification, NotificationType
from app.models.pothole_report import PotholeReport

log = logging.getLogger(__name__)

# The API event loop. Sync request threads cannot see it with get_running_loop().
_main_loop: Optional[asyncio.AbstractEventLoop] = None


def bind_event_loop(loop: asyncio.AbstractEventLoop) -> None:
    """Remember the FastAPI loop so sync routes can deliver notifications."""
    global _main_loop
    _main_loop = loop


# ── WebSocket manager (imported lazily to avoid circular import) ──────────────

def _get_ws_manager():
    from app.services.presence_service import manager
    return manager


# ── Core: Create ──────────────────────────────────────────────────────────────

def create_notification(
    db: Session,
    *,
    notification_type: NotificationType,
    title: str,
    message: str,
    recipient_user_id: Optional[uuid.UUID] = None,
    recipient_worker_id: Optional[uuid.UUID] = None,
    complaint_id: Optional[uuid.UUID] = None,
    assignment_id: Optional[uuid.UUID] = None,
    metadata: Optional[dict] = None,
    event_key: Optional[str] = None,
) -> Optional[Notification]:
    """
    Persist a notification and commit immediately.
    Returns the saved Notification, or None on duplicate constraint (idempotent).
    
    NOTE: This function commits its own transaction. It is always called AFTER
    the main assignment/report transaction has already been committed, so using
    a dedicated commit here is correct and safe.
    """
    recipient = recipient_user_id or recipient_worker_id
    reference = assignment_id or complaint_id
    key = event_key or f"{notification_type.value}:{recipient}:{reference}"
    notif = Notification(
        notification_type=notification_type,
        title=title,
        message=message,
        recipient_user_id=recipient_user_id,
        recipient_worker_id=recipient_worker_id,
        complaint_id=complaint_id,
        assignment_id=assignment_id,
        extra_data=metadata or {},
        is_read=False,
        created_at=datetime.now(timezone.utc),
        event_key=key[:255],
        push_status="pending",
    )
    try:
        db.add(notif)
        db.commit()          # ← commit immediately so notification is durable
        db.refresh(notif)
        log.debug("Notification saved: [%s] %s", notification_type.value, title)
        return notif
    except IntegrityError:
        db.rollback()
        log.debug("Duplicate notification suppressed: %s", notification_type)
        return None
    except Exception as exc:
        db.rollback()
        log.warning("create_notification failed: %s", exc)
        return None


# ── Core: Real-time delivery ──────────────────────────────────────────────────

def _realtime_payload(notification: Notification) -> dict:
    """Copy the fields the phone needs. Built before leaving the request thread."""
    return {
        "event": "notification",
        "notification_id": str(notification.id),
        "notification_type": notification.notification_type.value,
        "title": notification.title,
        "message": notification.message,
        "complaint_id": str(notification.complaint_id) if notification.complaint_id else None,
        "assignment_id": str(notification.assignment_id) if notification.assignment_id else None,
        "is_read": notification.is_read,
        "created_at": notification.created_at.isoformat() if notification.created_at else None,
        "metadata": notification.extra_data or {},
    }


async def deliver_realtime(
    user_id: Optional[str],
    worker_id: Optional[str],
    payload: dict,
) -> None:
    """Send one saved notification to a connected user or worker."""
    manager = _get_ws_manager()
    try:
        if user_id:
            connections = manager._user_connections.get(user_id, [])
            if not connections:
                log.info("Notification saved. User %s has no open notification connection.", user_id)
                return
            await manager.send_to_user(user_id, payload)
            log.info("Realtime notification sent to user %s", user_id)
        elif worker_id:
            connections = manager._worker_connections.get(worker_id, [])
            if not connections:
                log.info("Notification saved. Worker %s has no open notification connection.", worker_id)
                return
            await manager.send_to_worker(worker_id, payload)
            log.info("Realtime notification sent to worker %s", worker_id)
    except Exception as exc:
        log.warning("Real-time notification delivery failed: %s", type(exc).__name__)


async def send_realtime_notification(notification: Notification) -> None:
    """Send notification payload via WebSocket to a connected recipient."""
    await deliver_realtime(
        str(notification.recipient_user_id) if notification.recipient_user_id else None,
        str(notification.recipient_worker_id) if notification.recipient_worker_id else None,
        _realtime_payload(notification),
    )


# ── Core: FCM Push ────────────────────────────────────────────────────────────

def _record_push(
    notification_id: uuid.UUID,
    *,
    status: str,
    accepted: int = 0,
    failed: int = 0,
    names: Optional[list] = None,
    detail: str = "",
) -> None:
    """Store the push outcome on the existing notification. Never deletes it."""
    from app.database import SessionLocal
    db = SessionLocal()
    try:
        row = db.query(Notification).filter(Notification.id == notification_id).first()
        if row is None:
            return
        row.push_status = status
        row.push_accepted = accepted
        row.push_failed = failed
        row.fcm_message_names = names or []
        row.push_detail = detail[:500]
        db.commit()
    except Exception as exc:
        db.rollback()
        log.warning("Could not store FCM outcome: %s", exc)
    finally:
        db.close()


async def send_push_notification(notification_id: uuid.UUID) -> None:
    """
    Send the stored notification through FCM HTTP v1.
    Uses a fresh database session so a push failure cannot undo the complaint.
    """
    from app.database import SessionLocal
    from app.services import fcm_v1

    db = SessionLocal()
    try:
        notification = db.query(Notification).filter(Notification.id == notification_id).first()
        if notification is None:
            return
        account = fcm_v1.load_service_account()
        if account is None:
            _record_push(
                notification_id,
                status="skipped",
                detail="FCM is not configured. The notification is saved for in-app history.",
            )
            return

        query = db.query(DeviceToken).filter(DeviceToken.is_active == True)
        if notification.recipient_user_id:
            query = query.filter(
                DeviceToken.user_id == notification.recipient_user_id,
                DeviceToken.app_type == AppType.user,
            )
        elif notification.recipient_worker_id:
            query = query.filter(
                DeviceToken.worker_id == notification.recipient_worker_id,
                DeviceToken.app_type == AppType.worker,
            )
        else:
            _record_push(notification_id, status="skipped", detail="Notification has no recipient.")
            return

        devices = query.all()
        if not devices:
            _record_push(
                notification_id,
                status="no_devices",
                detail="No active device token. The notification stays in history until the app is opened.",
            )
            return

        data = {
            "notification_id": str(notification.id),
            "notification_type": notification.notification_type.value,
            "complaint_id": str(notification.complaint_id) if notification.complaint_id else "",
            "assignment_id": str(notification.assignment_id) if notification.assignment_id else "",
            "title": notification.title,
            "body": notification.message,
        }
        accepted = 0
        failed = 0
        names = []
        invalid = 0
        for device in devices:
            try:
                result = fcm_v1.send_to_token(
                    account, device.token, notification.title, notification.message, data,
                )
            except Exception as exc:
                failed += 1
                log.warning("FCM send failed: %s", type(exc).__name__)
                continue
            if result["accepted"]:
                accepted += 1
                if result.get("message_name"):
                    names.append(result["message_name"])
                device.last_used_at = datetime.now(timezone.utc)
            else:
                failed += 1
                if result.get("error_class") == "invalid_token":
                    device.is_active = False
                    invalid += 1
        db.commit()
        if accepted and not failed:
            status = "accepted"
        elif accepted:
            status = "partial"
        else:
            status = "failed"
        detail = (
            f"FCM accepted {accepted} of {accepted + failed} message(s). "
            "Acceptance is not confirmed device delivery."
        )
        if invalid:
            detail += f" Deactivated {invalid} invalid token(s)."
        _record_push(
            notification_id,
            status=status,
            accepted=accepted,
            failed=failed,
            names=names,
            detail=detail,
        )
        log.info("FCM outcome for %s: %s (%s accepted, %s failed)", notification_id, status, accepted, failed)
    except Exception as exc:
        log.warning("FCM push exception: %s", type(exc).__name__)
        _record_push(notification_id, status="failed", detail="Push failed before FCM returned a result.")
    finally:
        db.close()


# ── Core: Dispatch (create + deliver) ────────────────────────────────────────

def dispatch(
    db: Session,
    *,
    notification_type: NotificationType,
    title: str,
    message: str,
    recipient_user_id: Optional[uuid.UUID] = None,
    recipient_worker_id: Optional[uuid.UUID] = None,
    complaint_id: Optional[uuid.UUID] = None,
    assignment_id: Optional[uuid.UUID] = None,
    metadata: Optional[dict] = None,
    event_key: Optional[str] = None,
) -> Optional[Notification]:
    """
    Create + deliver a notification. Safe to call from sync DB service functions.
    Real-time and push are scheduled as background coroutines.
    """
    notif = create_notification(
        db,
        notification_type=notification_type,
        title=title,
        message=message,
        recipient_user_id=recipient_user_id,
        recipient_worker_id=recipient_worker_id,
        complaint_id=complaint_id,
        assignment_id=assignment_id,
        metadata=metadata,
        event_key=event_key,
    )
    if notif is None:
        return None  # duplicate suppressed

    notif_id = notif.id
    user_id = str(notif.recipient_user_id) if notif.recipient_user_id else None
    worker_id = str(notif.recipient_worker_id) if notif.recipient_worker_id else None
    payload = _realtime_payload(notif)
    _schedule_delivery(notif_id, user_id, worker_id, payload)
    return notif


def _schedule_delivery(
    notif_id: uuid.UUID,
    user_id: Optional[str],
    worker_id: Optional[str],
    payload: dict,
) -> None:
    """
    Run live delivery on the API event loop.
    Assignment and complaint routes are synchronous, so they run in a worker
    thread that has no loop of its own.
    """
    realtime = deliver_realtime(user_id, worker_id, payload)
    push = send_push_notification(notif_id)
    try:
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            loop = _main_loop
            if loop is None or loop.is_closed() or not loop.is_running():
                realtime.close()
                push.close()
                log.warning("Notification %s saved, but live delivery could not be scheduled", notif_id)
                _record_push(
                    notif_id,
                    status="pending",
                    detail="Saved. Push will be attempted when the API process can reach FCM.",
                )
                return
            _submit(loop, realtime)
            _submit(loop, push)
            log.info("Scheduled live notification %s", notif_id)
            return
        _track(loop.create_task(realtime))
        _track(loop.create_task(push))
        log.info("Scheduled live notification %s", notif_id)
    except Exception as exc:
        realtime.close()
        push.close()
        log.warning("Failed to schedule notification delivery: %s", type(exc).__name__)


def _submit(loop: asyncio.AbstractEventLoop, coro) -> None:
    future = asyncio.run_coroutine_threadsafe(coro, loop)
    future.add_done_callback(_log_task_error)


def _track(task: asyncio.Task) -> None:
    task.add_done_callback(_log_task_error)


def _log_task_error(task) -> None:
    try:
        exc = task.exception()
    except Exception:
        return
    if exc is not None:
        log.warning("Live notification task failed: %s", type(exc).__name__)


# ── Query: Get notifications ──────────────────────────────────────────────────

def get_notifications(
    db: Session,
    entity_id: uuid.UUID,
    role: str,  # "user", "admin", "worker"
    skip: int = 0,
    limit: int = 50,
) -> list[Notification]:
    """Return notifications for a specific user or worker (own only)."""
    query = db.query(Notification)
    if role == "worker":
        query = query.filter(Notification.recipient_worker_id == entity_id)
    else:
        # users and admins are stored in the users table
        query = query.filter(Notification.recipient_user_id == entity_id)
    return (
        query
        .order_by(Notification.created_at.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )


def get_unread_count(db: Session, entity_id: uuid.UUID, role: str) -> int:
    """Return unread notification count for a user or worker."""
    query = db.query(Notification).filter(Notification.is_read == False)
    if role == "worker":
        query = query.filter(Notification.recipient_worker_id == entity_id)
    else:
        query = query.filter(Notification.recipient_user_id == entity_id)
    return query.count()


# ── Mutation: Mark read ───────────────────────────────────────────────────────

def mark_as_read(
    db: Session,
    notification_id: uuid.UUID,
    entity_id: uuid.UUID,
    role: str,
) -> Optional[Notification]:
    """Mark a single notification as read. Returns None if not found / not owned."""
    notif = db.query(Notification).filter(Notification.id == notification_id).first()
    if notif is None:
        return None
    # Ownership check
    if role == "worker":
        if notif.recipient_worker_id != entity_id:
            return None
    else:
        if notif.recipient_user_id != entity_id:
            return None
    if not notif.is_read:
        notif.is_read = True
        notif.read_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(notif)
    return notif


def mark_all_read(db: Session, entity_id: uuid.UUID, role: str) -> int:
    """Mark all unread notifications as read. Returns count updated."""
    query = db.query(Notification).filter(Notification.is_read == False)
    if role == "worker":
        query = query.filter(Notification.recipient_worker_id == entity_id)
    else:
        query = query.filter(Notification.recipient_user_id == entity_id)
    now = datetime.now(timezone.utc)
    count = query.update({"is_read": True, "read_at": now}, synchronize_session=False)
    db.commit()
    return count


def delete_notification(
    db: Session,
    notification_id: uuid.UUID,
    entity_id: uuid.UUID,
    role: str,
) -> bool:
    """Delete a notification. Returns False if not found or not owned."""
    notif = db.query(Notification).filter(Notification.id == notification_id).first()
    if notif is None:
        return False
    if role == "worker":
        if notif.recipient_worker_id != entity_id:
            return False
    else:
        if notif.recipient_user_id != entity_id:
            return False
    db.delete(notif)
    db.commit()
    return True


# ── Device token management ───────────────────────────────────────────────────

def register_device_token(
    db: Session,
    token: str,
    app_type: AppType,
    device_type: str,
    user_id: Optional[uuid.UUID] = None,
    worker_id: Optional[uuid.UUID] = None,
) -> DeviceToken:
    """Upsert a device token. Reactivates if token already registered."""
    existing = (
        db.query(DeviceToken)
        .filter(DeviceToken.token == token, DeviceToken.app_type == app_type)
        .first()
    )
    now = datetime.now(timezone.utc)
    if existing:
        existing.is_active = True
        existing.last_used_at = now
        existing.updated_at = now
        if user_id:
            existing.user_id = user_id
            existing.worker_id = None
        if worker_id:
            existing.worker_id = worker_id
            existing.user_id = None
        db.commit()
        db.refresh(existing)
        return existing

    dt = DeviceToken(
        token=token,
        app_type=app_type,
        device_type=device_type,
        user_id=user_id,
        worker_id=worker_id,
        is_active=True,
        last_used_at=now,
    )
    db.add(dt)
    db.commit()
    db.refresh(dt)
    return dt


def deactivate_tokens(
    db: Session,
    user_id: Optional[uuid.UUID] = None,
    worker_id: Optional[uuid.UUID] = None,
    token: Optional[str] = None,
) -> None:
    """Deactivate device tokens on logout. A token is only removed for its owner."""
    query = db.query(DeviceToken).filter(DeviceToken.is_active == True)
    if user_id:
        query = query.filter(DeviceToken.user_id == user_id)
    elif worker_id:
        query = query.filter(DeviceToken.worker_id == worker_id)
    else:
        return
    if token:
        query = query.filter(DeviceToken.token == token)
    query.update({"is_active": False}, synchronize_session=False)
    db.commit()


# ═══════════════════════════════════════════════════════════════════════════════
# Event helper functions — one per notification event type.
# These are called from assignment_service and report_service.
# ═══════════════════════════════════════════════════════════════════════════════

def _short_id(complaint_id: uuid.UUID) -> str:
    """Convert UUID to a short display ID like PTH-1025."""
    return f"PTH-{str(complaint_id)[:8].upper()}"


def _complaint_label(complaint_type: str = "POTHOLE", waste_category: Optional[str] = None) -> tuple[str, str]:
    """Return (TitlePrefix, lowercase descriptor) tailored to complaint domain."""
    is_waste = (complaint_type or "POTHOLE").strip().upper() == "WASTE"
    if is_waste:
        cat = f" ({waste_category})" if waste_category else ""
        return "Waste", f"waste complaint{cat}"
    return "Pothole", "pothole complaint"


# ── User: Complaint submitted ─────────────────────────────────────────────────

def notify_complaint_submitted(
    db: Session,
    user_id: uuid.UUID,
    complaint_id: uuid.UUID,
    severity: str,
    address: Optional[str] = None,
    complaint_type: str = "POTHOLE",
    waste_category: Optional[str] = None,
) -> None:
    short = _short_id(complaint_id)
    title_prefix, desc = _complaint_label(complaint_type, waste_category)
    meta = {"severity": severity, "address": address, "complaint_type": complaint_type}
    if waste_category:
        meta["waste_category"] = waste_category
    dispatch(
        db,
        notification_type=NotificationType.USER_COMPLAINT_SUBMITTED,
        title=f"{title_prefix} Report Submitted",
        message=f"Your {desc} #{short} has been submitted successfully.",
        recipient_user_id=user_id,
        complaint_id=complaint_id,
        metadata=meta,
    )


# ── User: Complaint verified ──────────────────────────────────────────────────

def notify_complaint_verified(
    db: Session,
    user_id: uuid.UUID,
    complaint_id: uuid.UUID,
    complaint_type: str = "POTHOLE",
    waste_category: Optional[str] = None,
) -> None:
    short = _short_id(complaint_id)
    _, desc = _complaint_label(complaint_type, waste_category)
    dispatch(
        db,
        notification_type=NotificationType.USER_COMPLAINT_VERIFIED,
        title="Complaint Verified",
        message=f"Your {desc} #{short} has been verified and is ready for worker assignment.",
        recipient_user_id=user_id,
        complaint_id=complaint_id,
    )


# ── User: Worker assigned ─────────────────────────────────────────────────────

def notify_user_worker_assigned(
    db: Session,
    user_id: uuid.UUID,
    complaint_id: uuid.UUID,
    assignment_id: uuid.UUID,
    worker_name: str,
    complaint_type: str = "POTHOLE",
    waste_category: Optional[str] = None,
) -> None:
    short = _short_id(complaint_id)
    _, desc = _complaint_label(complaint_type, waste_category)
    dispatch(
        db,
        notification_type=NotificationType.USER_WORKER_ASSIGNED,
        title="Worker Assigned",
        message=f"A worker has been assigned to your {desc} #{short}.",
        recipient_user_id=user_id,
        complaint_id=complaint_id,
        assignment_id=assignment_id,
        metadata={"worker_name": worker_name, "complaint_type": complaint_type},
    )


# ── User: Repair started ──────────────────────────────────────────────────────

def notify_user_repair_started(
    db: Session,
    user_id: uuid.UUID,
    complaint_id: uuid.UUID,
    assignment_id: uuid.UUID,
) -> None:
    short = _short_id(complaint_id)
    dispatch(
        db,
        notification_type=NotificationType.USER_REPAIR_STARTED,
        title="Repair Started",
        message=f"Repair work for complaint #{short} has started.",
        recipient_user_id=user_id,
        complaint_id=complaint_id,
        assignment_id=assignment_id,
    )


# ── User: Repair completed ────────────────────────────────────────────────────

def notify_user_repair_completed(
    db: Session,
    user_id: uuid.UUID,
    complaint_id: uuid.UUID,
    assignment_id: uuid.UUID,
    complaint_type: str = "POTHOLE",
    waste_category: Optional[str] = None,
) -> None:
    short = _short_id(complaint_id)
    _, desc = _complaint_label(complaint_type, waste_category)
    is_waste = (complaint_type or "").strip().upper() == "WASTE"
    dispatch(
        db,
        notification_type=NotificationType.USER_REPAIR_COMPLETED,
        title="Task Completed" if is_waste else "Repair Completed",
        message=f"Work on your {desc} #{short} has been completed and is awaiting verification.",
        recipient_user_id=user_id,
        complaint_id=complaint_id,
        assignment_id=assignment_id,
    )


# ── User: Complaint resolved ──────────────────────────────────────────────────

def notify_user_complaint_resolved(
    db: Session,
    user_id: uuid.UUID,
    complaint_id: uuid.UUID,
    assignment_id: uuid.UUID,
    complaint_type: str = "POTHOLE",
    waste_category: Optional[str] = None,
) -> None:
    short = _short_id(complaint_id)
    _, desc = _complaint_label(complaint_type, waste_category)
    dispatch(
        db,
        notification_type=NotificationType.USER_COMPLAINT_RESOLVED,
        title="Complaint Resolved",
        message=f"Your {desc} #{short} has been resolved successfully.",
        recipient_user_id=user_id,
        complaint_id=complaint_id,
        assignment_id=assignment_id,
    )


# ── User: Rework required ─────────────────────────────────────────────────────

def notify_user_rework_required(
    db: Session,
    user_id: uuid.UUID,
    complaint_id: uuid.UUID,
    assignment_id: uuid.UUID,
    reason: Optional[str] = None,
) -> None:
    short = _short_id(complaint_id)
    msg = f"Additional repair work is required for complaint #{short}."
    if reason:
        msg += f" Reason: {reason}"
    dispatch(
        db,
        notification_type=NotificationType.USER_REWORK_REQUIRED,
        title="Repair Requires Rework",
        message=msg,
        recipient_user_id=user_id,
        complaint_id=complaint_id,
        assignment_id=assignment_id,
        metadata={"reason": reason},
    )


# ── Worker: New assignment ────────────────────────────────────────────────────

def notify_worker_new_assignment(
    db: Session,
    worker_id: uuid.UUID,
    complaint_id: uuid.UUID,
    assignment_id: uuid.UUID,
    severity: str,
    priority: str,
    address: Optional[str] = None,
    complaint_type: str = "POTHOLE",
    waste_category: Optional[str] = None,
) -> None:
    short = _short_id(complaint_id)
    title_prefix, _ = _complaint_label(complaint_type, waste_category)
    category_note = f" Waste: {waste_category}." if waste_category else ""
    meta = {
        "severity": severity,
        "priority": priority,
        "address": address,
        "complaint_type": complaint_type,
    }
    if waste_category:
        meta["waste_category"] = waste_category
    dispatch(
        db,
        notification_type=NotificationType.WORKER_NEW_ASSIGNMENT,
        title=f"New {title_prefix} Assigned",
        message=(
            f"You have been assigned complaint #{short}.{category_note} "
            f"Severity: {severity.upper()}, Priority: {priority.upper()}."
        ),
        recipient_worker_id=worker_id,
        complaint_id=complaint_id,
        assignment_id=assignment_id,
        metadata=meta,
    )


# ── Worker: Reassigned (old worker loses it) ──────────────────────────────────

def notify_worker_reassigned(
    db: Session,
    worker_id: uuid.UUID,
    complaint_id: uuid.UUID,
    assignment_id: uuid.UUID,
) -> None:
    short = _short_id(complaint_id)
    dispatch(
        db,
        notification_type=NotificationType.WORKER_ASSIGNMENT_REASSIGNED,
        title="Complaint Reassigned",
        message=f"Complaint #{short} has been reassigned to another worker.",
        recipient_worker_id=worker_id,
        complaint_id=complaint_id,
        assignment_id=assignment_id,
    )


# ── Worker: Rework required ───────────────────────────────────────────────────

def notify_worker_rework_required(
    db: Session,
    worker_id: uuid.UUID,
    complaint_id: uuid.UUID,
    assignment_id: uuid.UUID,
    reason: Optional[str] = None,
) -> None:
    short = _short_id(complaint_id)
    msg = f"Complaint #{short} requires additional repair work."
    if reason:
        msg += f" Admin note: {reason}"
    dispatch(
        db,
        notification_type=NotificationType.WORKER_REWORK_REQUIRED,
        title="Repair Requires Rework",
        message=msg,
        recipient_worker_id=worker_id,
        complaint_id=complaint_id,
        assignment_id=assignment_id,
        metadata={"reason": reason},
    )


# ── Admin: New complaint ──────────────────────────────────────────────────────

def notify_admin_new_complaint(
    db: Session,
    admin_user_id: uuid.UUID,
    complaint_id: uuid.UUID,
    severity: str,
    priority: str,
    complaint_type: str = "POTHOLE",
    waste_category: Optional[str] = None,
) -> None:
    short = _short_id(complaint_id)
    title_prefix, desc = _complaint_label(complaint_type, waste_category)
    meta = {
        "severity": severity,
        "priority": priority,
        "complaint_type": complaint_type,
    }
    if waste_category:
        meta["waste_category"] = waste_category
    dispatch(
        db,
        notification_type=NotificationType.ADMIN_NEW_COMPLAINT,
        title=f"New {title_prefix} Complaint",
        message=(
            f"New {desc} #{short} submitted. "
            f"Severity: {severity.upper()}, Priority: {priority.upper()}."
        ),
        recipient_user_id=admin_user_id,
        complaint_id=complaint_id,
        metadata=meta,
    )
    sev = (severity or "").lower()
    pri = (priority or "").lower()
    if sev == "high" or pri in {"high", "critical"} or "critical" in pri:
        dispatch(
            db,
            notification_type=NotificationType.ADMIN_HIGH_PRIORITY,
            title="High-Priority Complaint",
            message=f"Complaint #{short} needs attention. Severity: {severity.upper()}, Priority: {priority.upper()}.",
            recipient_user_id=admin_user_id,
            complaint_id=complaint_id,
            metadata={"severity": severity, "priority": priority},
        )


# ── Admin: Repair completed (needs verification) ──────────────────────────────

def notify_admin_repair_completed(
    db: Session,
    admin_user_id: uuid.UUID,
    complaint_id: uuid.UUID,
    assignment_id: uuid.UUID,
    worker_name: str,
) -> None:
    short = _short_id(complaint_id)
    dispatch(
        db,
        notification_type=NotificationType.ADMIN_REPAIR_COMPLETED,
        title="Repair Awaiting Verification",
        message=f"Worker {worker_name} has marked complaint #{short} as completed. Please verify.",
        recipient_user_id=admin_user_id,
        complaint_id=complaint_id,
        assignment_id=assignment_id,
        metadata={"worker_name": worker_name},
    )


def notify_admins_worker_offline(
    db: Session,
    worker_id: uuid.UUID,
    worker_name: str,
) -> None:
    """Tell each admin that a worker's device stopped heartbeating."""
    from app.models.user import User, UserRole
    minute = datetime.now(timezone.utc).strftime("%Y%m%d%H%M")
    admins = db.query(User).filter(User.role == UserRole.admin, User.is_active == True).all()
    for admin in admins:
        dispatch(
            db,
            notification_type=NotificationType.ADMIN_WORKER_OFFLINE,
            title="Worker Offline",
            message=f"{worker_name} is no longer connected.",
            recipient_user_id=admin.id,
            metadata={"worker_id": str(worker_id), "worker_name": worker_name},
            event_key=f"ADMIN_WORKER_OFFLINE:{admin.id}:{worker_id}:{minute}",
        )


def notify_worker_admin_verified(
    db: Session,
    worker_id: uuid.UUID,
    complaint_id: uuid.UUID,
    assignment_id: uuid.UUID,
) -> None:
    short = _short_id(complaint_id)
    dispatch(
        db,
        notification_type=NotificationType.WORKER_ADMIN_UPDATE,
        title="Admin Verified Repair",
        message=f"An admin verified your repair for complaint #{short}.",
        recipient_worker_id=worker_id,
        complaint_id=complaint_id,
        assignment_id=assignment_id,
    )
