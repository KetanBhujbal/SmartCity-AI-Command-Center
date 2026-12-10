"""
Report service — all business logic for pothole reports.

Responsibilities:
- Create report (calculates severity + priority)
- CRUD operations
- Status transition + audit trail
- Analytics aggregation
- Map data
"""
import logging
import uuid
import math
from datetime import datetime, timezone
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session
from sqlalchemy import String, case, cast, func, or_

from app.models.pothole_report import (
    PotholeReport,
    ReportStatus,
    SeverityLevel,
    PriorityLevel,
    DuplicateStatus,
    ComplaintType,
)
from app.models.detection_result import DetectionResult
from app.models.status_history import StatusHistory
from app.schemas.pothole_report import ReportCreate, StatusUpdate
from app.services.severity_service import (
    calculate_area_ratio,
    calculate_severity,
    calculate_priority,
)
from app.services.waste_inference import WASTE_CLASSES
from app.utils.storage import delete_image
import app.services.notification_service as ns

log = logging.getLogger(__name__)

_WASTE_SEVERITY_MAP: dict[str, tuple[SeverityLevel, PriorityLevel]] = {
    "Hazardous":      (SeverityLevel.high,   PriorityLevel.high),
    "Non-Recyclable": (SeverityLevel.medium, PriorityLevel.medium),
    "Organic":        (SeverityLevel.low,    PriorityLevel.low),
    "Recyclable":     (SeverityLevel.low,    PriorityLevel.low),
}


# ── Create ────────────────────────────────────────────────────────────────────

def create_report(
    db: Session,
    data: ReportCreate,
    image_url: str,
    image_width: int,
    image_height: int,
    user_id: Optional[uuid.UUID] = None,
    image_hash: Optional[str] = None,
    duplicate_status: DuplicateStatus = DuplicateStatus.NONE,
    duplicate_of: Optional[uuid.UUID] = None,
    duplicate_similarity: Optional[float] = None,
    duplicate_distance_meters: Optional[float] = None,
    duplicate_check_performed: bool = False,
) -> PotholeReport:
    """
    Create a new pothole report.

    Steps:
    1. Calculate area_ratio from normalised bbox
    2. Derive severity (rule-based on area_ratio)
    3. Derive priority (weighted formula)
    4. Persist PotholeReport (with duplicate fields)
    5. Archive DetectionResult (raw YOLO JSON)
    """
    is_waste = data.complaint_type == ComplaintType.WASTE
    if is_waste:
        area_ratio = 0.0
        severity, priority = _WASTE_SEVERITY_MAP.get(
            data.waste_category or "",
            (SeverityLevel.medium, PriorityLevel.medium),
        )
        effective_confidence = (
            data.waste_confidence
            if data.waste_confidence is not None
            else data.confidence
        )
        default_model = data.model_version or "waste_mobilenetv2_h5"
    else:
        area_ratio = calculate_area_ratio(
            data.bbox_width, data.bbox_height, image_width, image_height
        )
        severity = calculate_severity(area_ratio)
        priority = calculate_priority(severity, data.confidence, area_ratio)
        effective_confidence = data.confidence
        default_model = data.model_version or "yolov8n"

    now = datetime.now(timezone.utc)
    report = PotholeReport(
        user_id=user_id,
        image_url=image_url,
        latitude=data.latitude,
        longitude=data.longitude,
        address=data.address,
        confidence=effective_confidence,
        bbox_x=0.0 if is_waste else data.bbox_x,
        bbox_y=0.0 if is_waste else data.bbox_y,
        bbox_width=0.0 if is_waste else data.bbox_width,
        bbox_height=0.0 if is_waste else data.bbox_height,
        image_width=image_width,
        image_height=image_height,
        pothole_area_ratio=area_ratio,
        severity=severity,
        priority=priority,
        status=ReportStatus.pending,
        detected_at=data.detected_at,
        updated_at=now,
        # Duplicate detection
        image_hash=image_hash,
        duplicate_status=duplicate_status,
        duplicate_of=duplicate_of,
        duplicate_similarity=duplicate_similarity,
        duplicate_distance_meters=duplicate_distance_meters,
        duplicate_check_performed=duplicate_check_performed,
        user_confirmed_submission=data.user_confirmed_submission,
        # Waste classification metadata
        complaint_type=data.complaint_type.value,
        waste_category=data.waste_category if is_waste else None,
        waste_confidence=data.waste_confidence if is_waste else None,
        waste_probabilities=data.waste_probabilities if is_waste else None,
        waste_manual_override=bool(data.waste_manual_override) if is_waste else False,
    )
    db.add(report)
    db.flush()  # flush to get report.id before DetectionResult insert

    # Archive raw AI output (optional)
    det = DetectionResult(
        report_id=report.id,
        model_version=default_model,
        raw_detections=data.raw_detections,
        inference_time_ms=data.inference_time_ms,
    )
    db.add(det)

    db.commit()
    db.refresh(report)

    # ── Notifications ─────────────────────────────────────────────────────────
    try:
        if user_id:
            ns.notify_complaint_submitted(
                db,
                user_id=user_id,
                complaint_id=report.id,
                severity=report.severity.value,
                address=report.address,
                complaint_type=report.complaint_type,
                waste_category=report.waste_category,
            )
        # Notify admin of new complaint
        from app.models.user import User, UserRole
        admin = db.query(User).filter(User.role == UserRole.admin).first()
        if admin:
            ns.notify_admin_new_complaint(
                db,
                admin_user_id=admin.id,
                complaint_id=report.id,
                severity=report.severity.value,
                priority=report.priority.value,
                complaint_type=report.complaint_type,
                waste_category=report.waste_category,
            )
    except Exception as exc:
        log.warning("Notification dispatch failed in create_report: %s", exc)

    return report


def create_dual_report(
    db: Session,
    latitude: float,
    longitude: float,
    address: Optional[str],
    top_view_url: str,
    side_view_url: str,
    top_inference: dict,
    side_inference: dict,
    assessment: dict,
    user_id: Optional[uuid.UUID] = None,
    image_hash: Optional[str] = None,
    duplicate_status: DuplicateStatus = DuplicateStatus.NONE,
    duplicate_of: Optional[uuid.UUID] = None,
    duplicate_similarity: Optional[float] = None,
    duplicate_distance_meters: Optional[float] = None,
    duplicate_check_performed: bool = False,
    user_confirmed_submission: bool = False,
    model_version: str = "yolov8n",
    scored: Optional[dict] = None,
    image_rows: Optional[list] = None,
) -> PotholeReport:
    """
    Create a dual-view pothole report.

    Populates legacy single-view fields (from top view) for backward compat,
    plus all two-view assessment columns.
    """
    from app.models.pothole_report import ReportType, DepthCueLevel

    top_detected = top_inference.get("detected", False)
    top_conf     = top_inference.get("confidence", 0.0) if top_detected else 0.0
    # Use the real normalised box. A missed detection stays at 0 — do not
    # invent a 0.001×0.001 box, which forced every dual report to LOW.
    bbox_x = float(top_inference.get("bbox_x_norm") or 0.0)
    bbox_y = float(top_inference.get("bbox_y_norm") or 0.0)
    bbox_w = float(top_inference.get("bbox_w_norm") or 0.0) if top_detected else 0.0
    bbox_h = float(top_inference.get("bbox_h_norm") or 0.0) if top_detected else 0.0
    img_w  = int(top_inference.get("image_width") or 0) or 640
    img_h  = int(top_inference.get("image_height") or 0) or 640

    area_ratio = calculate_area_ratio(bbox_w, bbox_h, img_w, img_h)

    combined_data  = assessment.get("combined_assessment", {})
    top_view_data  = assessment.get("top_view", {})
    side_view_data = assessment.get("side_view", {})
    severity, priority = _labels_from_assessment(combined_data, area_ratio, top_conf)

    raw_depth_cue = side_view_data.get("depth_cue", "unavailable")
    try:
        depth_cue_enum = DepthCueLevel(raw_depth_cue)
    except ValueError:
        depth_cue_enum = DepthCueLevel.unavailable

    now = datetime.now(timezone.utc)
    report = PotholeReport(
        user_id                   = user_id,
        image_url                 = top_view_url,
        latitude                  = latitude,
        longitude                 = longitude,
        address                   = address,
        confidence                = round(top_conf, 4),
        bbox_x                    = bbox_x,
        bbox_y                    = bbox_y,
        bbox_width                = bbox_w,
        bbox_height               = bbox_h,
        image_width               = img_w,
        image_height              = img_h,
        pothole_area_ratio        = area_ratio,
        severity                  = severity,
        priority                  = priority,
        status                    = ReportStatus.pending,
        detected_at               = now,
        updated_at                = now,
        image_hash                = image_hash,
        duplicate_status          = duplicate_status,
        duplicate_of              = duplicate_of,
        duplicate_similarity      = duplicate_similarity,
        duplicate_distance_meters = duplicate_distance_meters,
        duplicate_check_performed = duplicate_check_performed,
        user_confirmed_submission = user_confirmed_submission,
        report_type               = ReportType.dual,
        top_view_image_path       = top_view_url,
        side_view_image_path      = side_view_url,
        top_view_confidence       = round(top_inference.get("confidence", 0.0), 4),
        side_view_confidence      = round(side_inference.get("confidence", 0.0), 4),
        top_view_measurements     = top_view_data.get("measurements"),
        side_view_depth_cue       = depth_cue_enum,
        combined_severity         = combined_data.get("severity"),
        priority_score            = combined_data.get("priority_score"),
        priority_category         = combined_data.get("priority_category"),
        assessment_quality        = combined_data.get("assessment_quality"),
        assessment_explanation    = combined_data.get("explanation"),
        manual_review_required    = combined_data.get("manual_review_required", False),
        model_version_two_view    = model_version,
        assessment_created_at     = now,
    )
    if scored:
        size = scored.get("size") or {}
        depth = scored.get("depth") or {}
        report.length_px = size.get("length_px")
        report.width_px = size.get("width_px")
        report.area_px = size.get("area_px")
        report.length_cm = size.get("length_cm")
        report.width_cm = size.get("width_cm")
        report.area_cm2 = size.get("area_cm2")
        report.measurement_unit = size.get("measurement_unit")
        report.measurement_method = size.get("measurement_method")
        report.measurement_confidence = scored.get("measurement_confidence")
        report.depth_cm = depth.get("depth_cm")
        report.depth_status = depth.get("depth_status")
        report.depth_note = depth.get("depth_note")
        report.road_type = scored.get("road_type")
        report.traffic_importance = scored.get("traffic_importance")
        report.severity_factors = scored.get("factors")
        report.measurement_warnings = scored.get("warnings")
        report.photo_requests = scored.get("photo_requests")
        report.side_view_depth_cue = DepthCueLevel.unavailable
        merged = dict(report.top_view_measurements or {})
        merged.update({k: v for k, v in size.items() if k != "note"})
        report.top_view_measurements = merged
    db.add(report)
    db.flush()

    from app.models.report_image import ReportImage
    for row in image_rows or []:
        infer = row.get("inference") or {}
        quality = row.get("quality") or {}
        db.add(ReportImage(
            report_id=report.id,
            view_role=row["view_role"],
            sort_order=row.get("sort_order", 0),
            image_url=row["image_url"],
            detected=bool(infer.get("detected")),
            confidence=infer.get("confidence"),
            bbox_width_px=infer.get("bbox_width_px"),
            bbox_height_px=infer.get("bbox_height_px"),
            area_ratio=infer.get("area_ratio"),
            image_quality=quality.get("image_quality"),
            partially_obscured=bool(quality.get("partially_obscured")),
        ))

    det = DetectionResult(
        report_id         = report.id,
        model_version     = model_version,
        raw_detections    = {
            "top_view":  top_inference,
            "side_view": side_inference,
            "assessment": combined_data,
            "extra_views": [
                {
                    "detected": (row.get("inference") or {}).get("detected"),
                    "confidence": (row.get("inference") or {}).get("confidence"),
                    "image_url": row.get("image_url"),
                }
                for row in (image_rows or [])
                if row.get("view_role") == "extra"
            ],
        },
        inference_time_ms = (
            (top_inference.get("inference_time_ms") or 0)
            + (side_inference.get("inference_time_ms") or 0)
        ),
    )
    db.add(det)
    db.commit()
    db.refresh(report)

    try:
        if user_id:
            ns.notify_complaint_submitted(
                db, user_id=user_id, complaint_id=report.id,
                severity=report.severity.value, address=report.address,
            )
        from app.models.user import User, UserRole
        admin = db.query(User).filter(User.role == UserRole.admin).first()
        if admin:
            ns.notify_admin_new_complaint(
                db, admin_user_id=admin.id, complaint_id=report.id,
                severity=report.severity.value, priority=report.priority.value,
            )
    except Exception as exc:
        log.warning("Notification dispatch failed in create_dual_report: %s", exc)

    return report


def _labels_from_assessment(
    combined: dict,
    area_ratio: float,
    confidence: float,
) -> tuple[SeverityLevel, PriorityLevel]:
    """
    Map the two-view assessment onto the legacy severity/priority columns.

    The list, map, and Android success screen read these enums. They must
    match the combined severity and the 0–100 priority category, not a
    separate formula that ignores the side view.
    """
    sev_map = {
        "LOW": SeverityLevel.low,
        "MEDIUM": SeverityLevel.medium,
        "HIGH": SeverityLevel.high,
    }
    raw_sev = str(combined.get("severity") or "").upper()
    severity = sev_map.get(raw_sev) or calculate_severity(area_ratio)

    category = str(combined.get("priority_category") or "").upper()
    if "CRITICAL" in category or category.startswith("HIGH"):
        priority = PriorityLevel.high
    elif "MEDIUM" in category:
        priority = PriorityLevel.medium
    elif "LOW" in category:
        priority = PriorityLevel.low
    else:
        priority = calculate_priority(severity, confidence, area_ratio)
    return severity, priority


def admin_override_assessment(
    db: Session,
    report_id: uuid.UUID,
    severity: Optional[str],
    priority_score: Optional[float],
    reason: str,
    changed_by_id: Optional[uuid.UUID] = None,
) -> PotholeReport:
    """
    Admin override for AI-assessed severity and/or priority score.

    Keeps original AI values; records admin decision separately.
    Does NOT silently overwrite AI results.
    """
    report = get_report_by_id(db, report_id)

    if severity and severity.upper() not in {"LOW", "MEDIUM", "HIGH"}:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Invalid severity '{severity}'. Must be LOW, MEDIUM, or HIGH.",
        )

    now = datetime.now(timezone.utc)
    changes = []

    if severity is not None:
        report.admin_verified_severity = severity.upper()
        changes.append(f"severity→{severity.upper()}")

    if priority_score is not None:
        report.admin_override_priority = priority_score
        changes.append(f"priority_score→{priority_score:.1f}")

    report.admin_override_reason  = reason
    report.admin_override_at      = now
    report.manual_review_required = False
    report.updated_at             = now

    history = StatusHistory(
        report_id   = report.id,
        from_status = report.status.value,
        to_status   = report.status.value,
        changed_by  = changed_by_id,
        reason      = f"[Admin Assessment Override] {', '.join(changes)}. Reason: {reason}",
    )
    db.add(history)
    db.commit()
    db.refresh(report)
    return report


# ── Read ──────────────────────────────────────────────────────────────────────


def get_reports(
    db: Session,
    severity: Optional[str] = None,
    status: Optional[str] = None,
    priority: Optional[str] = None,
    complaint_type: Optional[str] = None,
    waste_category: Optional[str] = None,
    search: Optional[str] = None,
    sort: str = "latest",
    page: int = 1,
    page_size: int = 20,
) -> tuple[int, list[PotholeReport]]:
    """Paginated list with optional severity/status/priority/type/waste filters."""
    query = db.query(PotholeReport)

    if severity:
        _validate_enum(severity, ["low", "medium", "high"], "severity")
        query = query.filter(PotholeReport.severity == severity)
    if status:
        valid_statuses = [s.value for s in ReportStatus]
        _validate_enum(status, valid_statuses, "status")
        query = query.filter(PotholeReport.status == status)
    if priority:
        _validate_enum(priority, ["low", "medium", "high"], "priority")
        query = query.filter(PotholeReport.priority == priority)
    if complaint_type:
        ct_upper = complaint_type.strip().upper()
        _validate_enum(ct_upper, ["POTHOLE", "WASTE", "ALL"], "complaint_type")
        if ct_upper != "ALL":
            query = query.filter(PotholeReport.complaint_type == ct_upper)
    if waste_category:
        _validate_enum(waste_category, list(WASTE_CLASSES), "waste_category")
        query = query.filter(
            PotholeReport.complaint_type == "WASTE",
            PotholeReport.waste_category == waste_category,
        )
    if search and search.strip():
        term = f"%{search.strip()}%"
        query = query.filter(or_(
            cast(PotholeReport.id, String).ilike(term),
            func.coalesce(PotholeReport.address, "").ilike(term),
            func.coalesce(PotholeReport.waste_category, "").ilike(term),
        ))

    if sort == "priority":
        priority_rank = case(
            (PotholeReport.priority == PriorityLevel.high, 0),
            (PotholeReport.priority == PriorityLevel.medium, 1),
            else_=2,
        )
        query = query.order_by(priority_rank, PotholeReport.created_at.desc())
    else:
        query = query.order_by(PotholeReport.created_at.desc())

    total = query.count()
    items = (
        query
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return total, items


def get_report_by_id(db: Session, report_id: uuid.UUID) -> PotholeReport:
    """Fetch a single report or raise 404."""
    report = db.query(PotholeReport).filter(PotholeReport.id == report_id).first()
    if not report:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Report {report_id} not found.",
        )
    return report


def get_map_reports(
    db: Session,
    severity: Optional[str] = None,
    status: Optional[str] = None,
    complaint_type: Optional[str] = None,
    waste_category: Optional[str] = None,
    limit: int = 2000,
) -> list[PotholeReport]:
    """Return lightweight rows for map rendering (max 2000)."""
    query = db.query(PotholeReport)
    if severity:
        query = query.filter(PotholeReport.severity == severity)
    if status:
        query = query.filter(PotholeReport.status == status)
    if complaint_type:
        ct_upper = complaint_type.strip().upper()
        _validate_enum(ct_upper, ["POTHOLE", "WASTE", "ALL"], "complaint_type")
        if ct_upper != "ALL":
            query = query.filter(PotholeReport.complaint_type == ct_upper)
    if waste_category:
        _validate_enum(waste_category, list(WASTE_CLASSES), "waste_category")
        query = query.filter(
            PotholeReport.complaint_type == "WASTE",
            PotholeReport.waste_category == waste_category,
        )
    return query.order_by(PotholeReport.created_at.desc()).limit(limit).all()


# ── Update ────────────────────────────────────────────────────────────────────

def update_report_status(
    db: Session,
    report_id: uuid.UUID,
    update: StatusUpdate,
    changed_by_id: Optional[uuid.UUID] = None,
) -> PotholeReport:
    """
    Change report status and append an audit record to status_history.

    Raises 404 if not found.
    """
    report = get_report_by_id(db, report_id)

    old_status = report.status.value
    new_status = update.status

    history = StatusHistory(
        report_id=report.id,
        from_status=old_status,
        to_status=new_status.value,
        changed_by=changed_by_id,
        reason=update.reason,
    )
    db.add(history)

    report.status = new_status
    report.updated_at = datetime.now(timezone.utc)
    if update.reason:
        report.notes = update.reason

    db.commit()
    db.refresh(report)

    # ── Notifications for verification ───────────────────────────────────────────
    try:
        if new_status == ReportStatus.verified and report.user_id:
            ns.notify_complaint_verified(
                db,
                user_id=report.user_id,
                complaint_id=report.id,
                complaint_type=report.complaint_type,
                waste_category=report.waste_category,
            )
    except Exception as exc:
        log.warning("Notification dispatch failed in update_report_status: %s", exc)

    return report


# ── Delete ────────────────────────────────────────────────────────────────────

def delete_report(db: Session, report_id: uuid.UUID) -> None:
    """Delete report from DB and remove its image from disk."""
    report = get_report_by_id(db, report_id)
    image_url = report.image_url
    db.delete(report)
    db.commit()
    delete_image(image_url)


def confirm_duplicate(
    db: Session,
    report_id: uuid.UUID,
    action: str,
    reason: Optional[str] = None,
    changed_by_id: Optional[uuid.UUID] = None,
) -> PotholeReport:
    """
    Admin action: confirm or reject a possible duplicate.

    action='confirm'  → duplicate_status = CONFIRMED
    action='reject'   → duplicate_status = REJECTED  (it's a valid unique report)

    The report is NOT deleted in either case — kept for audit/history.
    """
    report = get_report_by_id(db, report_id)

    if action == "confirm":
        new_dup_status = DuplicateStatus.CONFIRMED
        status_note = "Admin confirmed as duplicate"
    elif action == "reject":
        new_dup_status = DuplicateStatus.REJECTED
        status_note = "Admin marked as valid unique report"
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="action must be 'confirm' or 'reject'",
        )

    report.duplicate_status = new_dup_status
    report.updated_at = datetime.now(timezone.utc)
    if reason:
        report.notes = (report.notes or "") + f" | {status_note}: {reason}"
    else:
        report.notes = (report.notes or "") + f" | {status_note}"

    db.commit()
    db.refresh(report)
    return report


# ── Analytics ─────────────────────────────────────────────────────────────────

def get_analytics_summary(db: Session, complaint_type: str = "POTHOLE") -> dict:
    """
    Count reports by severity, priority, and status for dashboard widgets.
    Defaults to complaint_type='POTHOLE' so waste complaints never inflate
    pothole severity/status analytics, while also exposing waste breakdowns.
    """
    scope = (complaint_type or "POTHOLE").strip().upper()
    base = db.query(func.count(PotholeReport.id))
    if scope != "ALL":
        base = base.filter(PotholeReport.complaint_type == scope)
    total = base.scalar() or 0

    def _count(field, value) -> int:
        q = db.query(func.count(PotholeReport.id)).filter(field == value)
        if scope != "ALL":
            q = q.filter(PotholeReport.complaint_type == scope)
        return q.scalar() or 0

    pothole_total = (
        db.query(func.count(PotholeReport.id))
        .filter(PotholeReport.complaint_type == "POTHOLE")
        .scalar() or 0
    )
    waste_total = (
        db.query(func.count(PotholeReport.id))
        .filter(PotholeReport.complaint_type == "WASTE")
        .scalar() or 0
    )
    by_waste_category = {
        cat: (
            db.query(func.count(PotholeReport.id))
            .filter(
                PotholeReport.complaint_type == "WASTE",
                PotholeReport.waste_category == cat,
            )
            .scalar() or 0
        )
        for cat in WASTE_CLASSES
    }

    return {
        "total": total,
        "by_severity": {
            "low":    _count(PotholeReport.severity, SeverityLevel.low),
            "medium": _count(PotholeReport.severity, SeverityLevel.medium),
            "high":   _count(PotholeReport.severity, SeverityLevel.high),
        },
        "by_priority": {
            "low":    _count(PotholeReport.priority, PriorityLevel.low),
            "medium": _count(PotholeReport.priority, PriorityLevel.medium),
            "high":   _count(PotholeReport.priority, PriorityLevel.high),
        },
        "by_status": {
            "pending":             _count(PotholeReport.status, ReportStatus.pending),
            "verified":            _count(PotholeReport.status, ReportStatus.verified),
            "assigned":            _count(PotholeReport.status, ReportStatus.assigned),
            "in_progress":         _count(PotholeReport.status, ReportStatus.in_progress),
            "completed_by_worker": _count(PotholeReport.status, ReportStatus.completed_by_worker),
            "resolved":            _count(PotholeReport.status, ReportStatus.resolved),
        },
        "by_complaint_type": {
            "POTHOLE": pothole_total,
            "WASTE": waste_total,
        },
        "waste": {
            "total": waste_total,
            "by_category": by_waste_category,
        },
        "workers": _get_worker_summary(db),
    }


def _get_worker_summary(db: Session) -> dict:
    """Count workers by availability status."""
    try:
        from app.models.worker import Worker, AvailabilityStatus
        total = db.query(func.count(Worker.id)).filter(Worker.is_active == True).scalar() or 0
        available = (
            db.query(func.count(Worker.id))
            .filter(Worker.is_active == True, Worker.availability_status == AvailabilityStatus.available)
            .scalar() or 0
        )
        busy = (
            db.query(func.count(Worker.id))
            .filter(Worker.is_active == True, Worker.availability_status == AvailabilityStatus.busy)
            .scalar() or 0
        )
        offline = (
            db.query(func.count(Worker.id))
            .filter(Worker.is_active == True, Worker.availability_status == AvailabilityStatus.offline)
            .scalar() or 0
        )
        return {"total": total, "available": available, "busy": busy, "offline": offline}
    except Exception:
        return {"total": 0, "available": 0, "busy": 0, "offline": 0}



# ── Internal helpers ──────────────────────────────────────────────────────────

def _validate_enum(value: str, allowed: list[str], field: str) -> None:
    """Raise 422 if value is not in the allowed list."""
    if value not in allowed:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Invalid {field} '{value}'. Must be one of: {allowed}",
        )
