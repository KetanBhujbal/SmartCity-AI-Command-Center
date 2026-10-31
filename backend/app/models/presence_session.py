"""
PresenceSession ORM model — lightweight session tracking for presence management.

One active session per user/worker. Old sessions are revoked on new login.
Sessions are NOT used for JWT validation — JWT remains the auth mechanism.
Sessions are used to track heartbeat activity and enable presence expiry.

Fields:
  session_id  — UUID primary key
  entity_id   — UUID of the User or Worker (stored as string for cross-table FK)
  role        — "user" or "worker"
  created_at  — when the session was created (login time)
  last_seen   — updated on every heartbeat (server timestamp)
  expires_at  — JWT expiry time (for reference)
  revoked_at  — set when explicitly logged out; NULL = still active

Never stores passwords or raw authentication tokens.
"""
import uuid
import enum
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import String, DateTime, Enum as SAEnum, Index
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.types import GUID


class SessionRole(str, enum.Enum):
    user   = "user"
    worker = "worker"


class PresenceSession(Base):
    __tablename__ = "presence_sessions"

    session_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), primary_key=True, default=uuid.uuid4
    )

    # UUID of the User or Worker — stored as VARCHAR to avoid cross-table FK
    entity_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)

    # Role of the entity this session belongs to
    role: Mapped[SessionRole] = mapped_column(
        SAEnum(SessionRole, name="sessionrole"), nullable=False
    )

    # Login timestamp (server time)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    # Last heartbeat timestamp — updated by POST /presence/heartbeat
    last_seen: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    # JWT expiry (informational — presence timeout is separate from JWT expiry)
    expires_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # Set on explicit logout — NULL means session is still active
    revoked_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # Composite index for efficient active-session lookups
    __table_args__ = (
        Index("ix_presence_sessions_entity_role", "entity_id", "role"),
    )

    @property
    def is_active(self) -> bool:
        """Session is active if not revoked and not expired."""
        if self.revoked_at is not None:
            return False
        if self.expires_at is not None:
            return datetime.now(timezone.utc) < self.expires_at
        return True

    def __repr__(self) -> str:
        return (
            f"<PresenceSession entity={self.entity_id} role={self.role} "
            f"last_seen={self.last_seen} revoked={self.revoked_at is not None}>"
        )
