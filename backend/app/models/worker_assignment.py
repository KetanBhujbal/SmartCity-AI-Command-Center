"""
WorkerAssignment ORM model — tracks the assignment of a worker to a pothole complaint.

A complaint can be reassigned (history is preserved via is_current flag).
Only one assignment per complaint can have is_current=True at a time.

Status flow:
  ASSIGNED → IN_PROGRESS → COMPLETED_BY_WORKER → RESOLVED
                                                 ↓ (rejected)
                                              IN_PROGRESS
"""
import uuid
import enum
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import String, Boolean, DateTime, Text, Enum as SAEnum, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.types import GUID


class AssignmentStatus(str, enum.Enum):
    assigned              = "assigned"
    in_progress           = "in_progress"
    completed_by_worker   = "completed_by_worker"
    resolved              = "resolved"
    reassigned            = "reassigned"   # historical — this row was superseded
    rejected              = "rejected"     # admin rejected completion — rework needed


class WorkerAssignment(Base):
    __tablename__ = "worker_assignments"

    id: Mapped[uuid.UUID] = mapped_column(
        GUID(), primary_key=True, default=uuid.uuid4
    )

    # Foreign keys
    complaint_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("pothole_reports.id", ondelete="CASCADE"),
        nullable=False, index=True
    )
    worker_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("workers.id", ondelete="RESTRICT"),
        nullable=False, index=True
    )
    assigned_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        GUID(), ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True
    )

    # Assignment lifecycle timestamps
    assigned_at:   Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    started_at:    Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at:  Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    # Status of this assignment record
    status: Mapped[AssignmentStatus] = mapped_column(
        SAEnum(AssignmentStatus, name="assignmentstatus"),
        default=AssignmentStatus.assigned,
        nullable=False,
    )

    # Worker completion notes
    completion_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # After-repair image URL (worker uploads this on completion)
    after_image_url: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)

    # Reason provided when admin rejects or when reassigning
    rejection_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # True for the active assignment; False for historical/superseded ones
    is_current: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    # ── Relationships ──────────────────────────────────────────────────────────

    report: Mapped["PotholeReport"] = relationship(
        "PotholeReport",
        back_populates="assignments",
        foreign_keys=[complaint_id],
    )
    worker: Mapped["Worker"] = relationship(
        "Worker",
        back_populates="assignments",
        foreign_keys=[worker_id],
    )
    assigned_by_user: Mapped[Optional["User"]] = relationship(
        "User",
        foreign_keys=[assigned_by],
    )

    def __repr__(self) -> str:
        return (
            f"<WorkerAssignment complaint={self.complaint_id} "
            f"worker={self.worker_id} status={self.status} current={self.is_current}>"
        )
