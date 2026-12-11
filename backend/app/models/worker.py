"""
Worker ORM model — represents a field repair worker account.

Workers are separate from the User table so they can have:
  - A custom worker_id (e.g. WRK-001)
  - Area / zone assignment
  - Availability status (available/busy — work-readiness dimension)
  - Presence status (online/offline — heartbeat-driven connection dimension)
  - Coordinates for nearest-worker distance calculation

Presence vs Availability:
  presence_status   = "Is the worker's device connected and heartbeating?"
  availability_status = "Is the worker ready to receive new jobs?"

Example states:
  ONLINE + AVAILABLE  → logged in, can receive work
  ONLINE + BUSY       → logged in, currently working
  OFFLINE             → not connected (heartbeat timed out or logged out)
"""
import uuid
import enum
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import String, Float, Integer, Boolean, DateTime, Text, Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.types import GUID
from app.models.user import PresenceStatus


class AvailabilityStatus(str, enum.Enum):
    available = "available"
    busy      = "busy"
    offline   = "offline"  # kept for legacy display; use presence_status for actual offline state


class Worker(Base):
    __tablename__ = "workers"

    id: Mapped[uuid.UUID] = mapped_column(
        GUID(), primary_key=True, default=uuid.uuid4
    )

    # Human-readable worker identifier (e.g. WRK-001)
    worker_id: Mapped[str] = mapped_column(
        String(50), unique=True, index=True, nullable=False
    )

    full_name: Mapped[str] = mapped_column(String(255), nullable=False)
    mobile:    Mapped[str] = mapped_column(String(20),  nullable=False)
    email:     Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)

    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)

    # Operational zone / area label
    area: Mapped[str] = mapped_column(String(255), nullable=False)

    # Registered / latest GPS coordinates used for Haversine distance calculation
    latitude:  Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    longitude: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    location_updated_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    location_accuracy_m: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    # Strict domain specialization for assignment eligibility: "POTHOLE", "WASTE", or NULL (Unclassified)
    worker_type: Mapped[Optional[str]] = mapped_column(String(16), nullable=True, index=True)

    # Optional: free-text specialization note (e.g. "Asphalt patching")
    specialization: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    # Work-readiness dimension (available / busy)
    # This tracks whether the worker can accept new jobs.
    # It is automatically updated when assignments are created/completed.
    availability_status: Mapped[AvailabilityStatus] = mapped_column(
        SAEnum(AvailabilityStatus, name="availabilitystatus"),
        default=AvailabilityStatus.available,
        nullable=False,
    )

    # Maximum concurrent active jobs before worker is considered BUSY
    max_workload: Mapped[int] = mapped_column(Integer, default=5, nullable=False)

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

    # ── Presence fields ────────────────────────────────────────────────────────
    # Determined by backend heartbeat tracking — NOT set by clients directly.
    # Online = backend received a valid authenticated heartbeat within timeout window.
    # Offline = heartbeat timed out OR explicit logout.
    presence_status: Mapped[PresenceStatus] = mapped_column(
        SAEnum(PresenceStatus, name="presencestatus"),
        default=PresenceStatus.offline,
        nullable=False,
    )
    last_seen: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # ── Relationships ──────────────────────────────────────────────────────────

    assignments: Mapped[list["WorkerAssignment"]] = relationship(
        "WorkerAssignment",
        back_populates="worker",
        foreign_keys="WorkerAssignment.worker_id",
    )

    def __repr__(self) -> str:
        return (
            f"<Worker {self.worker_id} {self.full_name} "
            f"[presence={self.presence_status} avail={self.availability_status}]>"
        )
