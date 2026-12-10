"""
PotholeReport ORM model — the central table of the system.

Two-view assessment fields (added in v2):
  report_type          single | dual  — 'single' for legacy reports
  top_view_image_path  stored path for top-view photo
  side_view_image_path stored path for side-view photo
  top_view_confidence  YOLO confidence for top view
  side_view_confidence YOLO confidence for side view
  top_view_measurements JSON — bbox px, area ratio, image quality
  side_view_depth_cue  classified depth cue level
  combined_severity    LOW | MEDIUM | HIGH from dual-view analysis
  priority_score       0–100 configurable weighted score
  priority_category    LOW PRIORITY | MEDIUM PRIORITY | HIGH PRIORITY | CRITICAL PRIORITY
  assessment_quality   HIGH | MEDIUM | LOW | REVIEW REQUIRED
  assessment_explanation  human-readable explanation string
  manual_review_required  flag for insufficient evidence
  model_version_two_view  model identifier used for dual analysis
  assessment_created_at   timestamp of assessment run
"""
import uuid
import enum
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import String, Float, Integer, Text, DateTime, Boolean, Enum as SAEnum, ForeignKey, Index, JSON
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.types import GUID


class SeverityLevel(str, enum.Enum):
    low = "low"
    medium = "medium"
    high = "high"


class PriorityLevel(str, enum.Enum):
    low = "low"
    medium = "medium"
    high = "high"


class ReportStatus(str, enum.Enum):
    pending              = "pending"
    verified             = "verified"
    assigned             = "assigned"
    in_progress          = "in_progress"
    completed_by_worker  = "completed_by_worker"  # worker finished, awaiting admin verify
    resolved             = "resolved"


class DuplicateStatus(str, enum.Enum):
    """Tracks duplicate-detection outcome for a pothole report."""
    NONE      = "NONE"       # No duplicate check performed or no match found
    POSSIBLE  = "POSSIBLE"   # Similarity > 85% AND distance < 20m — user was warned
    CONFIRMED = "CONFIRMED"  # Admin confirmed this report IS a duplicate
    REJECTED  = "REJECTED"   # Admin marked as a valid unique report despite similarity


class ReportType(str, enum.Enum):
    """Whether the report was submitted with one or two photos."""
    single = "single"  # Legacy single-image report
    dual   = "dual"    # New two-photo (top + side) report


class DepthCueLevel(str, enum.Enum):
    """Visual depth cue classification from side-view analysis.

    These are visual estimates from a single RGB photograph, NOT physical
    depth measurements in centimetres.
    """
    low        = "low"        # Minimal visible depth cues
    moderate   = "moderate"   # Moderate visible depth cues
    high       = "high"       # Strong visible depth cues
    unavailable = "unavailable"  # Side view insufficient for classification


class AssessmentQuality(str, enum.Enum):
    """Quality of the combined two-view assessment."""
    high            = "HIGH"
    medium          = "MEDIUM"
    low             = "LOW"
    review_required = "REVIEW REQUIRED"


class ComplaintType(str, enum.Enum):
    """High-level complaint domain stored in pothole_reports."""
    POTHOLE = "POTHOLE"
    WASTE   = "WASTE"


class PotholeReport(Base):
    __tablename__ = "pothole_reports"

    id: Mapped[uuid.UUID] = mapped_column(
        GUID(), primary_key=True, default=uuid.uuid4
    )

    # Who submitted (nullable → anonymous from Android)
    user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        GUID(), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )

    # Image storage path / URL
    image_url: Mapped[str] = mapped_column(String(512), nullable=False)

    # GPS location
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    address: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)

    # AI detection confidence (0.0-1.0) — NOTE: this is NOT severity
    confidence: Mapped[float] = mapped_column(Float, nullable=False)

    # Bounding box (normalised 0–1 coordinates relative to image size)
    bbox_x: Mapped[float] = mapped_column(Float, nullable=False)
    bbox_y: Mapped[float] = mapped_column(Float, nullable=False)
    bbox_width: Mapped[float] = mapped_column(Float, nullable=False)
    bbox_height: Mapped[float] = mapped_column(Float, nullable=False)

    # Original image dimensions (pixels)
    image_width: Mapped[int] = mapped_column(Integer, nullable=False)
    image_height: Mapped[int] = mapped_column(Integer, nullable=False)

    # Calculated: (bbox_w × bbox_h) — drives severity (NOT confidence)
    pothole_area_ratio: Mapped[float] = mapped_column(Float, nullable=False)

    # Rule-based severity derived from area_ratio
    severity: Mapped[SeverityLevel] = mapped_column(
        SAEnum(SeverityLevel, name="severitylevel"), nullable=False, index=True
    )

    # Operational priority (weighted formula combining severity + confidence + area)
    priority: Mapped[PriorityLevel] = mapped_column(
        SAEnum(PriorityLevel, name="prioritylevel"), nullable=False, index=True
    )

    # Workflow status
    status: Mapped[ReportStatus] = mapped_column(
        SAEnum(ReportStatus, name="reportstatus"),
        default=ReportStatus.pending,
        nullable=False,
        index=True,
    )
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Timestamps
    detected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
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

    # ── Two-view assessment fields (v2) ────────────────────────────────────────
    # All nullable for backward compatibility with legacy single-image reports.

    # Report type: single (legacy) or dual (new two-photo workflow)
    report_type: Mapped[ReportType] = mapped_column(
        SAEnum(ReportType, name="reporttype"),
        default=ReportType.single,
        nullable=False,
        server_default="single",
    )

    # Paths to the two uploaded photos
    top_view_image_path: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    side_view_image_path: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)

    # Separate YOLO confidence for each view
    top_view_confidence: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    side_view_confidence: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    # Structured top-view measurements (JSON: bbox_width_px, bbox_height_px,
    # area_ratio, detected, image_quality, partially_obscured, etc.)
    top_view_measurements: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)

    # Side-view visual depth cue classification (NOT a physical measurement)
    side_view_depth_cue: Mapped[Optional[DepthCueLevel]] = mapped_column(
        SAEnum(DepthCueLevel, name="depthcuelevel"), nullable=True
    )

    # Combined assessment results
    combined_severity: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)
    priority_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    priority_category: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    assessment_quality: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    assessment_explanation: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Flags
    manual_review_required: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False, server_default="0"
    )

    # Admin override fields
    admin_verified_severity: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)
    admin_override_priority: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    admin_override_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    admin_override_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    # Model tracking
    model_version_two_view: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    assessment_created_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    # ── Multi-photo measurements (nullable; centimetres only with a real scale) ─
    length_px: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    width_px: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    area_px: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    length_cm: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    width_cm: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    area_cm2: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    measurement_unit: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)
    measurement_method: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    measurement_confidence: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    depth_cm: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    depth_status: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    depth_note: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    road_type: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    traffic_importance: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    severity_factors: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    measurement_warnings: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    photo_requests: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)

    # ── Duplicate detection fields ─────────────────────────────────────────────

    # Perceptual hash (pHash) of the submitted image — 64-char hex string
    image_hash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=False)

    # Outcome of the duplicate check for this report
    duplicate_status: Mapped[DuplicateStatus] = mapped_column(
        SAEnum(DuplicateStatus, name="duplicatestatus"),
        default=DuplicateStatus.NONE,
        nullable=False,
        server_default="NONE",
    )

    # The existing report this is a possible duplicate of (self-referential FK)
    duplicate_of: Mapped[Optional[uuid.UUID]] = mapped_column(
        GUID(), ForeignKey("pothole_reports.id", ondelete="SET NULL"), nullable=True
    )

    # Computed pHash similarity score (0–100)
    duplicate_similarity: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    # Haversine distance to the duplicate candidate (meters)
    duplicate_distance_meters: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    # Whether the Android client performed a duplicate check before submitting
    duplicate_check_performed: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False, server_default="0"
    )

    # Whether the user chose "Submit Anyway" despite the duplicate warning
    user_confirmed_submission: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False, server_default="0"
    )

    # ── Waste complaint fields (additive, nullable/defaulted for legacy rows) ─
    complaint_type: Mapped[str] = mapped_column(
        String(16), default="POTHOLE", nullable=False, server_default="POTHOLE"
    )
    waste_category: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    waste_confidence: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    waste_probabilities: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    waste_manual_override: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False, server_default="0"
    )

    # ── Relationships ──────────────────────────────────────────────────────────

    user: Mapped[Optional["User"]] = relationship(
        "User", back_populates="reports", foreign_keys=[user_id]
    )
    detection_results: Mapped[list["DetectionResult"]] = relationship(
        "DetectionResult", back_populates="report", cascade="all, delete-orphan"
    )
    status_history: Mapped[list["StatusHistory"]] = relationship(
        "StatusHistory", back_populates="report", cascade="all, delete-orphan"
    )
    assignments: Mapped[list["WorkerAssignment"]] = relationship(
        "WorkerAssignment",
        back_populates="report",
        foreign_keys="WorkerAssignment.complaint_id",
        cascade="all, delete-orphan",
    )
    images: Mapped[list["ReportImage"]] = relationship(
        "ReportImage",
        back_populates="report",
        cascade="all, delete-orphan",
        order_by="ReportImage.sort_order",
    )

    # Composite indexes for common filter queries
    __table_args__ = (
        Index("ix_reports_lat_lng", "latitude", "longitude"),
        Index("ix_reports_severity_status", "severity", "status"),
        Index("ix_reports_created_at", "created_at"),
        Index("ix_reports_duplicate_status", "duplicate_status"),
        Index("ix_reports_report_type", "report_type"),
        Index("ix_reports_manual_review", "manual_review_required"),
        Index("ix_reports_priority_score", "priority_score"),
        Index("ix_reports_complaint_type", "complaint_type"),
        Index("ix_reports_waste_category", "waste_category"),
    )

    def __repr__(self) -> str:
        return f"<PotholeReport id={self.id} severity={self.severity} status={self.status} dup={self.duplicate_status}>"
