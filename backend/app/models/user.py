"""
User ORM model.
"""
import uuid
from datetime import datetime, timezone
from sqlalchemy import String, Boolean, DateTime, Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship
import enum

from app.database import Base
from app.models.types import GUID


class UserRole(str, enum.Enum):
    admin  = "admin"
    user   = "user"
    worker = "worker"  # field worker — authenticates against Worker table


class PresenceStatus(str, enum.Enum):
    """Online/Offline presence state — determined by backend heartbeat tracking.

    ONLINE  = backend has received a valid authenticated heartbeat recently.
    OFFLINE = no recent heartbeat OR explicit logout.

    NOTE: This is set by the server only. Clients cannot set this directly.
    """
    online  = "online"
    offline = "offline"


class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(
        GUID(), primary_key=True, default=uuid.uuid4
    )
    email: Mapped[str] = mapped_column(
        String(255), unique=True, index=True, nullable=False
    )
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    full_name: Mapped[str] = mapped_column(String(255), nullable=False)
    phone: Mapped[str | None] = mapped_column(String(20), nullable=True)
    role: Mapped[UserRole] = mapped_column(
        SAEnum(UserRole, name="userrole"), default=UserRole.user, nullable=False
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    # ── Presence fields ────────────────────────────────────────────────────────
    # Determined by backend heartbeat tracking — NOT set by clients directly.
    presence_status: Mapped[PresenceStatus] = mapped_column(
        SAEnum(PresenceStatus, name="presencestatus"),
        default=PresenceStatus.offline,
        nullable=False,
    )
    last_seen: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # Relationships
    reports: Mapped[list["PotholeReport"]] = relationship(
        "PotholeReport",
        back_populates="user",
        foreign_keys="PotholeReport.user_id",
    )
    status_changes: Mapped[list["StatusHistory"]] = relationship(
        "StatusHistory", back_populates="changed_by_user"
    )
    presence_sessions: Mapped[list["PresenceSession"]] = relationship(
        "PresenceSession",
        primaryjoin="and_(foreign(PresenceSession.entity_id) == cast(User.id, String), PresenceSession.role == 'user')",
        viewonly=True,
    )

    def __repr__(self) -> str:
        return f"<User id={self.id} email={self.email} role={self.role} presence={self.presence_status}>"
