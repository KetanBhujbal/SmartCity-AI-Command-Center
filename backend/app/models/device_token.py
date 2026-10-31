"""
DeviceToken ORM model.

Stores FCM (Firebase Cloud Messaging) push tokens for registered devices.
Multiple devices per user/worker are supported.
Tokens are deactivated on logout but not deleted (for audit trail).

Token lifecycle:
  Register → active=True, last_used_at updated
  Logout   → active=False
  Re-login → existing token reactivated (or new row if token changed)
  Token refresh (FCM) → onNewToken() updates token in AuthPrefs + re-registers
"""
import uuid
import enum
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import String, Boolean, DateTime, Enum as SAEnum, ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.types import GUID


class DeviceType(str, enum.Enum):
    android = "android"
    ios     = "ios"
    web     = "web"


class AppType(str, enum.Enum):
    user   = "user"
    worker = "worker"


class DeviceToken(Base):
    __tablename__ = "device_tokens"

    id: Mapped[uuid.UUID] = mapped_column(
        GUID(), primary_key=True, default=uuid.uuid4
    )

    # Exactly one of user_id / worker_id is set
    user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        GUID(), ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True
    )
    worker_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        GUID(), ForeignKey("workers.id", ondelete="CASCADE"), nullable=True, index=True
    )

    token: Mapped[str] = mapped_column(String(512), nullable=False)
    device_type: Mapped[DeviceType] = mapped_column(
        SAEnum(DeviceType, name="devicetype"), default=DeviceType.android, nullable=False
    )
    app_type: Mapped[AppType] = mapped_column(
        SAEnum(AppType, name="apptype"), nullable=False
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    last_used_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # Relationships
    user: Mapped[Optional["User"]] = relationship("User", foreign_keys=[user_id])
    worker: Mapped[Optional["Worker"]] = relationship("Worker", foreign_keys=[worker_id])

    __table_args__ = (
        # One row per (token, app_type) — prevents duplicate registrations
        UniqueConstraint("token", "app_type", name="uq_device_token_apptype"),
    )

    def __repr__(self) -> str:
        return (
            f"<DeviceToken id={self.id} user={self.user_id} worker={self.worker_id} "
            f"active={self.is_active} type={self.app_type}>"
        )
