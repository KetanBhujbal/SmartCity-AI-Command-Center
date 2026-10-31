"""
DetectionResult — stores raw YOLO JSON output per report.
"""
import uuid
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import String, Float, DateTime, ForeignKey, JSON
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.types import GUID


class DetectionResult(Base):
    __tablename__ = "detection_results"

    id: Mapped[uuid.UUID] = mapped_column(
        GUID(), primary_key=True, default=uuid.uuid4
    )
    report_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("pothole_reports.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    model_version: Mapped[str] = mapped_column(
        String(64), nullable=False, default="yolov8n"
    )
    # Generic JSON (not JSONB) — works with both PostgreSQL and SQLite
    raw_detections: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    inference_time_ms: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    report: Mapped["PotholeReport"] = relationship(
        "PotholeReport", back_populates="detection_results"
    )

    def __repr__(self) -> str:
        return f"<DetectionResult id={self.id} report_id={self.report_id}>"
