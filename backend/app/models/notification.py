"""
Notification ORM model.

A notification belongs to exactly one recipient — either a user (including admin)
or a worker. The backend derives recipient identity from the JWT; clients never
supply recipient IDs.

Idempotency:
  Duplicate notifications for the same event are prevented via unique constraints on
  (assignment_id, notification_type, recipient_user_id) and
  (assignment_id, notification_type, recipient_worker_id).
"""
import uuid
import enum
from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import (
    String, Boolean, DateTime, Text, Integer, Enum as SAEnum,
    ForeignKey, Index, JSON, UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.types import GUID


class NotificationType(str, enum.Enum):
    # ── User events ───────────────────────────────────────────────────────────
    USER_COMPLAINT_SUBMITTED  = "USER_COMPLAINT_SUBMITTED"
    USER_COMPLAINT_VERIFIED   = "USER_COMPLAINT_VERIFIED"
    USER_WORKER_ASSIGNED      = "USER_WORKER_ASSIGNED"
    USER_REPAIR_STARTED       = "USER_REPAIR_STARTED"
    USER_REPAIR_COMPLETED     = "USER_REPAIR_COMPLETED"
    USER_COMPLAINT_RESOLVED   = "USER_COMPLAINT_RESOLVED"
    USER_REWORK_REQUIRED      = "USER_REWORK_REQUIRED"

    # ── Worker events ─────────────────────────────────────────────────────────
    WORKER_NEW_ASSIGNMENT        = "WORKER_NEW_ASSIGNMENT"
    WORKER_ASSIGNMENT_REASSIGNED = "WORKER_ASSIGNMENT_REASSIGNED"
    WORKER_REWORK_REQUIRED       = "WORKER_REWORK_REQUIRED"
    WORKER_ASSIGNMENT_CANCELLED  = "WORKER_ASSIGNMENT_CANCELLED"
    WORKER_ADMIN_UPDATE          = "WORKER_ADMIN_UPDATE"

    # ── Admin events ──────────────────────────────────────────────────────────
    ADMIN_NEW_COMPLAINT    = "ADMIN_NEW_COMPLAINT"
    ADMIN_HIGH_PRIORITY    = "ADMIN_HIGH_PRIORITY"
    ADMIN_REPAIR_COMPLETED = "ADMIN_REPAIR_COMPLETED"
    ADMIN_WORKER_OFFLINE   = "ADMIN_WORKER_OFFLINE"


class Notification(Base):
    __tablename__ = "notifications"

    id: Mapped[uuid.UUID] = mapped_column(
        GUID(), primary_key=True, default=uuid.uuid4
    )

    # ── Recipient — exactly one of these is set ───────────────────────────────
    recipient_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        GUID(), ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True
    )
    recipient_worker_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        GUID(), ForeignKey("workers.id", ondelete="CASCADE"), nullable=True, index=True
    )

    # ── Content ───────────────────────────────────────────────────────────────
    notification_type: Mapped[NotificationType] = mapped_column(
        SAEnum(NotificationType, name="notificationtype"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)

    # ── References ────────────────────────────────────────────────────────────
    complaint_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        GUID(), ForeignKey("pothole_reports.id", ondelete="SET NULL"), nullable=True
    )
    assignment_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        GUID(), ForeignKey("worker_assignments.id", ondelete="SET NULL"), nullable=True
    )

    # Extra structured data (severity, location, etc.)
    extra_data: Mapped[Optional[Any]] = mapped_column("metadata", JSON, nullable=True)

    # ── State ─────────────────────────────────────────────────────────────────
    is_read: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    read_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    # ── Timestamps ────────────────────────────────────────────────────────────
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    # Idempotency key for events that have no assignment id.
    event_key: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    # Push outcome. "accepted" means FCM took the message, not that the phone showed it.
    push_status: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    push_accepted: Mapped[int] = mapped_column(Integer, default=0, nullable=False, server_default="0")
    push_failed: Mapped[int] = mapped_column(Integer, default=0, nullable=False, server_default="0")
    fcm_message_names: Mapped[Optional[Any]] = mapped_column(JSON, nullable=True)
    push_detail: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # ── Relationships ─────────────────────────────────────────────────────────
    recipient_user: Mapped[Optional["User"]] = relationship(
        "User", foreign_keys=[recipient_user_id]
    )
    recipient_worker: Mapped[Optional["Worker"]] = relationship(
        "Worker", foreign_keys=[recipient_worker_id]
    )
    complaint: Mapped[Optional["PotholeReport"]] = relationship(
        "PotholeReport", foreign_keys=[complaint_id]
    )

    # ── Constraints + Indexes ─────────────────────────────────────────────────
    __table_args__ = (
        # Prevent duplicate notifications for the same event+recipient
        UniqueConstraint(
            "assignment_id", "notification_type", "recipient_user_id",
            name="uq_notif_assignment_type_user",
        ),
        UniqueConstraint(
            "assignment_id", "notification_type", "recipient_worker_id",
            name="uq_notif_assignment_type_worker",
        ),
        Index("ix_notifications_created_at", "created_at"),
        Index("ix_notifications_is_read", "is_read"),
    )

    def __repr__(self) -> str:
        return (
            f"<Notification id={self.id} type={self.notification_type} "
            f"user={self.recipient_user_id} worker={self.recipient_worker_id} read={self.is_read}>"
        )
