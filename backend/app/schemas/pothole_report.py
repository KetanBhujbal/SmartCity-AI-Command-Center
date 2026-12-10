"""
Pydantic schemas for PotholeReport — request, response, status update, map, pagination.

Separation of concerns:
- ReportCreate  : what Android/clients POST (multipart form fields, not this schema directly)
- ReportResponse: what is returned for any report read
- ReportDetailResponse: extended view including status history
- StatusUpdate  : body for PUT /api/reports/{id}/status
- MapMarkerResponse: lightweight payload for map tiles
- PaginatedReports: paginated list wrapper
- DuplicateCheckResponse: result of POST /api/reports/check-duplicate
"""
import uuid
from datetime import datetime
from typing import Optional, Any, List, Dict
from pydantic import BaseModel, Field, ConfigDict, field_validator, model_validator

from app.models.pothole_report import SeverityLevel, PriorityLevel, ReportStatus, DuplicateStatus, ReportType, ComplaintType
from app.services.waste_inference import WASTE_CLASSES


class ReporterInfo(BaseModel):
    """Reporter contact details embedded in report responses."""
    name: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


# ── Inbound ───────────────────────────────────────────────────────────────────

class ReportCreate(BaseModel):
    """Internal schema built from multipart form fields before DB write."""
    model_config = ConfigDict(protected_namespaces=())

    latitude: float = Field(..., ge=-90.0, le=90.0, description="GPS latitude (-90 to 90)")
    longitude: float = Field(..., ge=-180.0, le=180.0, description="GPS longitude (-180 to 180)")
    address: Optional[str] = Field(None, max_length=512, description="Human-readable address (optional)")
    confidence: float = Field(..., ge=0.0, le=1.0, description="AI detection confidence (0.0-1.0)")

    # Bounding box — normalised 0-1 relative to image dimensions
    bbox_x: float = Field(..., ge=0.0, le=1.0, description="Bounding box left-x (normalised)")
    bbox_y: float = Field(..., ge=0.0, le=1.0, description="Bounding box top-y (normalised)")
    bbox_width: float = Field(..., ge=0.0, le=1.0, description="Bounding box width (normalised)")
    bbox_height: float = Field(..., ge=0.0, le=1.0, description="Bounding box height (normalised)")

    # Original image dimensions in pixels
    image_width: int = Field(..., gt=0, le=16000, description="Original image width (px)")
    image_height: int = Field(..., gt=0, le=16000, description="Original image height (px)")

    detected_at: datetime = Field(..., description="Timestamp when AI ran detection")

    # Optional AI metadata for archiving
    raw_detections: Optional[Any] = Field(None, description="Raw YOLO output JSON")
    model_version: Optional[str] = Field("yolov8n", max_length=64, description="YOLO model version used")
    inference_time_ms: Optional[float] = Field(None, ge=0, description="Inference duration (ms)")

    # Duplicate confirmation flag — set to True when user chose "Submit Anyway"
    user_confirmed_submission: bool = Field(False, description="User confirmed despite duplicate warning")

    # Waste classification metadata (used when complaint_type == 'WASTE')
    complaint_type: ComplaintType = Field(ComplaintType.POTHOLE, description="'POTHOLE' or 'WASTE'")
    waste_category: Optional[str] = Field(None, max_length=32, description="Predicted or selected waste category")
    waste_confidence: Optional[float] = Field(None, ge=0.0, le=1.0, description="Waste classifier confidence")
    waste_probabilities: Optional[Dict[str, float]] = Field(None, description="Probabilities for the 4 waste classes")
    waste_manual_override: bool = Field(False, description="True if user manually chose/corrected waste category")

    @model_validator(mode="after")
    def validate_complaint_fields(self) -> "ReportCreate":
        if self.complaint_type == ComplaintType.POTHOLE:
            if self.bbox_width <= 0 or self.bbox_height <= 0:
                raise ValueError("Bounding box width/height must be greater than 0")
        elif self.complaint_type == ComplaintType.WASTE:
            if not self.waste_category or self.waste_category not in WASTE_CLASSES:
                raise ValueError(
                    f"waste_category must be one of: {list(WASTE_CLASSES)}"
                )
        return self


class StatusUpdate(BaseModel):
    """
    Body for PUT /api/reports/{id}/status.

    Valid workflow transitions:
      pending → verified → assigned → in_progress → resolved
    """
    status: ReportStatus = Field(..., description="New status to set")
    reason: Optional[str] = Field(
        None,
        max_length=1000,
        description="Optional reason / admin note for this status change"
    )

    @field_validator("status")
    @classmethod
    def validate_status(cls, v: ReportStatus) -> ReportStatus:
        valid = [s.value for s in ReportStatus]
        if v not in ReportStatus:
            raise ValueError(f"Status must be one of: {valid}")
        return v


class DuplicateAction(BaseModel):
    """Body for PUT /api/reports/{id}/duplicate — admin confirms or rejects duplicate."""
    action: str = Field(..., description="'confirm' or 'reject'")
    reason: Optional[str] = Field(None, max_length=500)


class AdminSeverityOverride(BaseModel):
    """Body for PUT /api/reports/{id}/override — admin overrides severity/priority."""
    severity: Optional[str] = Field(
        None,
        description="Override severity: LOW | MEDIUM | HIGH",
        pattern="^(LOW|MEDIUM|HIGH|low|medium|high)$",
    )
    priority_score: Optional[float] = Field(None, ge=0.0, le=100.0)
    reason: str = Field(..., min_length=1, max_length=1000, description="Required reason for override")


# ── Outbound ──────────────────────────────────────────────────────────────────

class StatusHistoryItem(BaseModel):
    id: uuid.UUID
    from_status: str
    to_status: str
    reason: Optional[str]
    changed_at: datetime

    model_config = ConfigDict(from_attributes=True)


class DuplicateCheckResponse(BaseModel):
    """Response for POST /api/reports/check-duplicate."""
    possible_duplicate: bool
    similarity: float = 0.0
    distance_meters: float = 0.0
    existing_report_id: Optional[uuid.UUID] = None
    existing_report_status: Optional[str] = None
    existing_image_url: Optional[str] = None


class ReportImageItem(BaseModel):
    """One photo attached to a complaint. Extra angles are the same pothole."""
    view_role: str
    image_url: str
    detected: bool = False
    confidence: Optional[float] = None
    image_quality: Optional[str] = None
    partially_obscured: bool = False

    model_config = ConfigDict(from_attributes=True)


class ReportResponse(BaseModel):
    """Standard report response — all fields stored in DB."""
    id: uuid.UUID = Field(..., description="Unique report ID (UUID)")
    user_id: Optional[uuid.UUID] = Field(None, description="Submitting user (null = anonymous)")

    # Reporter info (populated from joined User row)
    reporter: Optional[ReporterInfo] = None
    assigned_worker_name: Optional[str] = None

    # Image
    image_url: str = Field(..., description="Relative URL to the stored image")

    # Location
    latitude: float
    longitude: float
    address: Optional[str]

    # AI detection data
    confidence: float = Field(..., description="AI model detection confidence (0.0-1.0)")
    bbox_x: float
    bbox_y: float
    bbox_width: float
    bbox_height: float
    image_width: int
    image_height: int
    pothole_area_ratio: float = Field(
        ...,
        description="bbox_w * bbox_h (normalised). Drives severity, NOT the same as confidence."
    )

    # Calculated classification
    severity: SeverityLevel = Field(
        ...,
        description="Physical severity: low (<5%), medium (5-15%), high (>15%) of image area"
    )
    priority: PriorityLevel = Field(
        ...,
        description="Operational priority based on severity + confidence + area"
    )
    status: ReportStatus = Field(..., description="Workflow status")
    notes: Optional[str]

    # Timestamps
    detected_at: datetime
    created_at: datetime
    updated_at: datetime

    # Duplicate detection fields
    duplicate_status: DuplicateStatus = DuplicateStatus.NONE
    duplicate_of: Optional[uuid.UUID] = None
    duplicate_similarity: Optional[float] = None
    duplicate_distance_meters: Optional[float] = None
    duplicate_check_performed: bool = False
    user_confirmed_submission: bool = False

    # ── Two-view assessment fields (v2) ────────────────────────────────────
    # All Optional for backward compatibility with legacy single-image reports.
    report_type: Optional[str] = Field("single", description="'single' or 'dual'")
    top_view_image_path: Optional[str] = None
    side_view_image_path: Optional[str] = None
    top_view_confidence: Optional[float] = None
    side_view_confidence: Optional[float] = None
    top_view_measurements: Optional[Dict[str, Any]] = None
    side_view_depth_cue: Optional[str] = None
    combined_severity: Optional[str] = None
    priority_score: Optional[float] = None
    priority_category: Optional[str] = None
    assessment_quality: Optional[str] = None
    assessment_explanation: Optional[str] = None
    manual_review_required: bool = False
    admin_verified_severity: Optional[str] = None
    admin_override_priority: Optional[float] = None
    admin_override_reason: Optional[str] = None
    model_version_two_view: Optional[str] = None
    assessment_created_at: Optional[datetime] = None

    # Multi-photo measurements. Centimetres and depth are null without a real scale.
    length_px: Optional[float] = None
    width_px: Optional[float] = None
    area_px: Optional[float] = None
    length_cm: Optional[float] = None
    width_cm: Optional[float] = None
    area_cm2: Optional[float] = None
    measurement_unit: Optional[str] = None
    measurement_method: Optional[str] = None
    measurement_confidence: Optional[float] = None
    depth_cm: Optional[float] = None
    depth_status: Optional[str] = None
    depth_note: Optional[str] = None
    road_type: Optional[str] = None
    traffic_importance: Optional[str] = None
    severity_factors: Optional[List[Dict[str, Any]]] = None
    measurement_warnings: Optional[List[str]] = None
    photo_requests: Optional[List[Dict[str, Any]]] = None
    images: List[ReportImageItem] = []

    # Waste complaint metadata (backward-compatible defaults for legacy rows)
    complaint_type: str = "POTHOLE"
    waste_category: Optional[str] = None
    waste_confidence: Optional[float] = None
    waste_probabilities: Optional[Dict[str, float]] = None
    waste_manual_override: bool = False

    model_config = ConfigDict(from_attributes=True)


class ReportDetailResponse(ReportResponse):
    """Full report with status audit history and current worker assignment."""
    status_history: List[StatusHistoryItem] = []
    # Current active assignment info (assignment_id, after_image_url, etc.)
    # None when no worker has been assigned yet.
    assignment: Optional[Any] = None

    model_config = ConfigDict(from_attributes=True)


class MapMarkerResponse(BaseModel):
    """Lightweight response for map marker rendering (Leaflet / OpenStreetMap)."""
    id: uuid.UUID
    latitude: float
    longitude: float
    severity: SeverityLevel
    priority: PriorityLevel
    confidence: float
    status: ReportStatus
    detected_at: datetime
    address: Optional[str]
    image_url: Optional[str] = None
    duplicate_status: DuplicateStatus = DuplicateStatus.NONE
    complaint_type: str = "POTHOLE"
    waste_category: Optional[str] = None
    waste_confidence: Optional[float] = None

    model_config = ConfigDict(from_attributes=True)


class PaginatedReports(BaseModel):
    """Paginated list of reports with metadata."""
    total: int = Field(..., description="Total records matching the filter")
    page: int = Field(..., description="Current page number")
    page_size: int = Field(..., description="Records per page")
    pages: int = Field(..., description="Total number of pages")
    items: List[ReportResponse]


# ── Dual-view analysis schemas ────────────────────────────────────────────────

class TopViewResult(BaseModel):
    """Results from analysing the top-view photograph."""
    detected: bool
    confidence: float
    measurements: Optional[Dict[str, Any]] = None  # pixel-based bbox + area_ratio
    image_quality: Optional[str] = None            # good | poor | unknown
    area_class: Optional[str] = None               # small | medium | large | not_detected
    is_placeholder: bool = False                   # True if COCO fallback model used


class SideViewResult(BaseModel):
    """Results from analysing the side-view photograph."""
    detected: bool
    confidence: float
    depth_cue: Optional[str] = None               # low | moderate | high | unavailable
    measurement_status: Optional[str] = None       # visual_estimate | not_detected | error
    deformation_notes: Optional[str] = None        # human-readable observation
    is_placeholder: bool = False


class CombinedAssessment(BaseModel):
    """Combined two-view severity and priority assessment."""
    severity: str                     # LOW | MEDIUM | HIGH
    priority_score: float             # 0–100
    priority_category: str            # LOW PRIORITY | MEDIUM PRIORITY | HIGH PRIORITY | CRITICAL PRIORITY
    assessment_quality: str           # HIGH | MEDIUM | LOW | REVIEW REQUIRED
    manual_review_required: bool
    views_disagree: bool = False
    explanation: str


class DualAnalysisResponse(BaseModel):
    """
    Response for POST /api/reports/analyze-dual.

    All values are derived from real YOLO inference on the submitted images.
    No values are hardcoded or mocked.

    IMPORTANT NOTES embedded in this response:
    - confidence fields = model detection confidence, NOT severity
    - measurements are pixel-based, NOT real-world metres
    - depth_cue is a VISUAL ESTIMATE, NOT a physical depth in centimetres
    - is_placeholder = True means the COCO fallback model was used (not pothole-specific)
    """
    success: bool
    top_view: TopViewResult
    side_view: SideViewResult
    combined_assessment: CombinedAssessment
    # Pass-through fields for the Android result screen to pre-populate submit form
    top_view_inference_ms: Optional[float] = None
    side_view_inference_ms: Optional[float] = None
    model_info: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
    measurements: Optional[Dict[str, Any]] = None
    depth: Optional[Dict[str, Any]] = None
    factors: Optional[List[Dict[str, Any]]] = None
    warnings: Optional[List[str]] = None
    photo_requests: Optional[List[Dict[str, Any]]] = None
    can_submit_with_unknown: bool = True
    photo_count: int = 2


class DualCheckDuplicateResponse(BaseModel):
    """Duplicate check response for two-image submissions."""
    possible_duplicate: bool
    similarity: float = 0.0
    distance_meters: float = 0.0
    existing_report_id: Optional[uuid.UUID] = None
    existing_report_status: Optional[str] = None
    existing_image_url: Optional[str] = None
    # Which view matched (top | side | single | unknown)
    matched_view: Optional[str] = None


class ReportCreateDual(BaseModel):
    """
    Convenience schema for the dual-view submit endpoint.
    Actual data comes from the multipart form, not JSON body.
    """
    latitude: float
    longitude: float
    address: Optional[str] = None
    user_confirmed_submission: bool = False
