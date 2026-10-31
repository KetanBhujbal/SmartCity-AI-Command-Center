"""
Photos attached to one pothole complaint.

A complaint has one top view, one side view, and up to three extra angles
(five photos total). Extra photos document the same pothole. They do not
create extra complaints.
"""
import uuid
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import String, Float, Integer, Boolean, DateTime, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.types import GUID


class ReportImage(Base):
    __tablename__ = "report_images"

    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=uuid.uuid4)
    report_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("pothole_reports.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    view_role: Mapped[str] = mapped_column(String(16), nullable=False)  # top | side | extra
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    image_url: Mapped[str] = mapped_column(String(512), nullable=False)
    detected: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    confidence: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    bbox_width_px: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    bbox_height_px: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    area_ratio: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    image_quality: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)
    partially_obscured: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    report: Mapped["PotholeReport"] = relationship("PotholeReport", back_populates="images")
