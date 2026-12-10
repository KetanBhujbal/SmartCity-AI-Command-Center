"""
Reports router — Phase 2 + Duplicate Detection + Two-View Assessment (v2).

Endpoints:
  POST   /api/reports/check-duplicate  Duplicate check before submission
  POST   /api/reports/analyze-dual     Analyze both photos WITHOUT creating a complaint
  POST   /api/reports/                 Submit a new single-image report (legacy, multipart)
  POST   /api/reports/submit-dual      Submit a dual-view complaint (after analyze-dual)
  GET    /api/reports/                 List all reports (paginated, filterable)
  GET    /api/reports/map              Map markers (lightweight, no auth)
  GET    /api/reports/{id}             Get single report with history
  PUT    /api/reports/{id}/status      Update report status (admin)
  PATCH  /api/reports/{id}/status      Alias for PUT (same handler)
  PUT    /api/reports/{id}/duplicate   Admin: confirm or reject duplicate
  PUT    /api/reports/{id}/override    Admin: override severity/priority assessment
  DELETE /api/reports/{id}             Delete report + image (admin)
"""
import json
import math
import uuid
from datetime import datetime
from typing import Optional

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Path,
    Query,
    UploadFile,
    status,
    Request,
)
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models.user import User
from app.schemas.pothole_report import (
    AdminSeverityOverride,
    DuplicateAction,
    DuplicateCheckResponse,
    DualAnalysisResponse,
    DualCheckDuplicateResponse,
    MapMarkerResponse,
    PaginatedReports,
    ReportDetailResponse,
    ReportCreate,
    ReportResponse,
    ReporterInfo,
    StatusUpdate,
    TopViewResult,
    SideViewResult,
    CombinedAssessment,
)
from app.services import report_service
from app.services.duplicate_service import check_duplicate, compute_phash
from app.utils.security import require_admin
from app.utils.storage import save_image, save_image_from_bytes

settings = get_settings()
router = APIRouter(prefix="/reports", tags=["Reports"])


# ── Helper: build absolute image URL from request ─────────────────────────────

def _absolute_url(request: Request, relative: str) -> str:
    """Convert /uploads/foo.jpg → http://host:port/uploads/foo.jpg"""
    return str(request.base_url).rstrip("/") + relative


def _blank(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


async def _extra_payloads(files: Optional[list[UploadFile]]) -> list[tuple[bytes, str, str]]:
    """Read up to three additional angles. They belong to the same complaint."""
    if not files:
        return []
    payloads = []
    for upload in files:
        if upload is None:
            continue
        data = await upload.read()
        if not data:
            continue
        payloads.append((
            data,
            upload.content_type or "image/jpeg",
            upload.filename or "extra.jpg",
        ))
    if len(payloads) > 3:
        raise HTTPException(
            status_code=422,
            detail="At most 5 photos in total: top view, side view, and 3 additional angles.",
        )
    return payloads


def _assess_views(
    top_bytes: bytes,
    side_bytes: bytes,
    extras: list[bytes],
    *,
    reference_length_cm: Optional[float] = None,
    reference_length_px: Optional[float] = None,
    pixels_per_cm: Optional[float] = None,
    depth_reference_cm: Optional[float] = None,
    depth_reference_px: Optional[float] = None,
    road_type: Optional[str] = None,
    traffic_importance: Optional[str] = None,
    top_hash: Optional[str] = None,
    side_hash: Optional[str] = None,
) -> dict:
    """Run YOLO once per photo and score one pothole. Extra photos are evidence."""
    from app.services.assessment_service import assess_dual_view
    from app.services.measurement_service import (
        estimate_depth,
        estimate_plan_size,
        quality_from_bytes,
        score_complaint,
    )
    from app.services.yolo_inference import get_model_info, run_inference_on_bytes

    top_infer = run_inference_on_bytes(top_bytes, view_label="top_view")
    side_infer = run_inference_on_bytes(side_bytes, view_label="side_view")
    seen = {digest for digest in (top_hash, side_hash) if digest}
    kept_extras = []
    skipped = 0
    for data in extras:
        digest = compute_phash(data)
        if digest and digest in seen:
            skipped += 1
            continue
        if digest:
            seen.add(digest)
        infer = run_inference_on_bytes(data, view_label="extra")
        kept_extras.append({
            "bytes": data,
            "inference": infer,
            "quality": quality_from_bytes(data, infer),
        })

    assessment = assess_dual_view(top_infer, side_infer)
    top_quality = quality_from_bytes(top_bytes, top_infer)
    side_quality = quality_from_bytes(side_bytes, side_infer)
    size = estimate_plan_size(
        top_infer,
        reference_length_cm=reference_length_cm,
        reference_length_px=reference_length_px,
        pixels_per_cm=pixels_per_cm,
    )
    depth = estimate_depth(
        side_infer,
        depth_reference_cm=depth_reference_cm,
        depth_reference_px=depth_reference_px,
    )
    scored = score_complaint(
        top_inference=top_infer,
        side_inference=side_infer,
        size=size,
        depth=depth,
        road_type=_blank(road_type),
        traffic_importance=_blank(traffic_importance),
        top_quality=top_quality,
        side_quality=side_quality,
        photo_count=2 + len(kept_extras),
    )
    if skipped:
        note = (
            "A repeated photo matched the top or side view and was not counted as another pothole."
        )
        scored["warnings"].append(note)
        scored["explanation"] = f"{scored['explanation']} {note}"

    combined = assessment["combined_assessment"]
    combined["severity"] = scored["severity"]
    combined["priority_score"] = scored["priority_score"]
    combined["priority_category"] = scored["priority_category"]
    combined["assessment_quality"] = scored["assessment_quality"]
    combined["manual_review_required"] = scored["manual_review_required"]
    combined["views_disagree"] = scored["views_disagree"]
    combined["explanation"] = scored["explanation"]
    assessment["side_view"]["depth_cue"] = "unavailable"
    assessment["side_view"]["measurement_status"] = (
        "reference_scaled" if depth.get("depth_status") == "measured" else "unknown"
    )
    assessment["side_view"]["deformation_notes"] = depth.get("depth_note")
    measurements = assessment["top_view"].get("measurements") or {}
    measurements.update({key: value for key, value in size.items() if value is not None})
    assessment["top_view"]["measurements"] = measurements
    assessment["top_view"]["image_quality"] = top_quality.get("image_quality")

    return {
        "top_infer": top_infer,
        "side_infer": side_infer,
        "extras": kept_extras,
        "assessment": assessment,
        "scored": scored,
        "top_quality": top_quality,
        "side_quality": side_quality,
        "model_info": get_model_info(),
    }


def _with_reporter(report, db: Session) -> dict:
    """
    Convert a PotholeReport ORM object to a dict and attach reporter info.
    Used so FastAPI can serialise the response_model correctly.
    """
    data = ReportResponse.model_validate(report).model_dump()
    if report.user_id:
        user = db.query(User).filter(User.id == report.user_id).first()
        if user:
            data["reporter"] = ReporterInfo(
                name=user.full_name,
                email=user.email,
                phone=user.phone,
            ).model_dump()
    try:
        from app.models.worker_assignment import WorkerAssignment
        from app.models.worker import Worker
        current = (
            db.query(WorkerAssignment)
            .filter(
                WorkerAssignment.complaint_id == report.id,
                WorkerAssignment.is_current == True,
            )
            .first()
        )
        if current:
            worker = db.query(Worker).filter(Worker.id == current.worker_id).first()
            data["assigned_worker_name"] = worker.full_name if worker else None
    except Exception:
        data["assigned_worker_name"] = None
    return data


# ── POST /api/reports/check-duplicate ────────────────────────────────────────

@router.post(
    "/check-duplicate",
    response_model=DuplicateCheckResponse,
    summary="Check if a report is a possible duplicate",
    description="""
Check whether a new pothole image+location matches an existing report.

**Duplicate criteria (any of):**
- Near-identical photo (similarity ≥ 92%)
- Within 80 m and similarity ≥ 70%
- Within 200 m and similarity ≥ 85%

**Form fields:**
- `image` — JPEG/PNG/WebP photo
- `latitude` / `longitude` — GPS coordinates of the new pothole

**Returns:**
- `possible_duplicate: true` with similarity %, distance, and existing report info
- `possible_duplicate: false` if no match
""",
)
async def check_duplicate_endpoint(
    image: UploadFile = File(..., description="Photo to check"),
    latitude: float = Form(..., ge=-90.0, le=90.0),
    longitude: float = Form(..., ge=-180.0, le=180.0),
    complaint_type: str = Form("POTHOLE", description="'POTHOLE' or 'WASTE'"),
    db: Session = Depends(get_db),
):
    image_bytes = await image.read()
    norm_type = (complaint_type or "POTHOLE").strip().upper()
    if norm_type not in ("POTHOLE", "WASTE"):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="complaint_type must be POTHOLE or WASTE",
        )
    result = check_duplicate(db, image_bytes, latitude, longitude, complaint_type=norm_type)

    return DuplicateCheckResponse(
        possible_duplicate=result.possible_duplicate,
        similarity=result.similarity,
        distance_meters=result.distance_meters,
        existing_report_id=result.existing_report_id,
        existing_report_status=result.existing_report_status,
        existing_image_url=result.existing_image_url,
    )


# ── POST /api/reports/analyze-dual ───────────────────────────────────────────

@router.post(
    "/analyze-dual",
    response_model=DualAnalysisResponse,
    summary="Analyze both photos (top view + side view) — NO complaint created",
    description="""
Analyze a top-view and side-view photograph of the same pothole.

**This endpoint does NOT create a complaint.** Use `POST /api/reports/submit-dual`
to submit the complaint after the user confirms the analysis result.

**Form fields:**
- `top_view_image`  — photo captured from above the pothole
- `side_view_image` — photo from a low side angle showing depth cues
- `latitude` / `longitude` — current GPS coordinates (mandatory)

**Important notes:**
- All confidence values indicate model detection confidence, NOT severity.
- Length and width are centimetres only when `pixels_per_cm` or a reference length is supplied. Otherwise they are pixels.
- Depth is centimetres only when a side-view reference scale is supplied. Otherwise it is Unknown / Requires Additional Measurement.
- Optional `extra_images` (up to 3) document the same pothole. They do not create extra complaints.
- If `is_placeholder=true` in the response, the COCO generic model was used (not pothole-specific).
""",
)
async def analyze_dual(
    request: Request,
    top_view_image: UploadFile = File(..., description="Top-view photo of the pothole"),
    side_view_image: UploadFile = File(..., description="Side-view photo of the pothole"),
    latitude: float = Form(..., ge=-90.0, le=90.0, description="GPS latitude (mandatory)"),
    longitude: float = Form(..., ge=-180.0, le=180.0, description="GPS longitude (mandatory)"),
    extra_images: Optional[list[UploadFile]] = File(None),
    road_type: Optional[str] = Form(None),
    traffic_importance: Optional[str] = Form(None),
    reference_length_cm: Optional[float] = Form(None),
    reference_length_px: Optional[float] = Form(None),
    pixels_per_cm: Optional[float] = Form(None),
    depth_reference_cm: Optional[float] = Form(None),
    depth_reference_px: Optional[float] = Form(None),
    db: Session = Depends(get_db),
):
    # ── 1. Validate GPS ─────────────────────────────────────────────────────
    if abs(latitude) < 0.001 and abs(longitude) < 0.001:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Valid GPS coordinates are required. Location appears to be (0,0).",
        )

    # ── 2. Read both images ─────────────────────────────────────────────────
    top_bytes  = await top_view_image.read()
    side_bytes = await side_view_image.read()

    if not top_bytes:
        raise HTTPException(422, "Top-view image is empty.")
    if not side_bytes:
        raise HTTPException(422, "Side-view image is empty.")

    # ── 3. Basic duplicate-image check (same image uploaded twice) ──────────
    top_hash  = compute_phash(top_bytes)
    side_hash = compute_phash(side_bytes)
    if top_hash and side_hash and top_hash == side_hash:
        raise HTTPException(
            status_code=422,
            detail=(
                "The same image was uploaded for both top view and side view. "
                "Please provide different photographs showing different perspectives."
            ),
        )

    extra_payloads = await _extra_payloads(extra_images)

    # ── 4–5. YOLO on every photo, then one honest assessment ────────────────
    try:
        bundle = _assess_views(
            top_bytes, side_bytes, [item[0] for item in extra_payloads],
            reference_length_cm=reference_length_cm,
            reference_length_px=reference_length_px,
            pixels_per_cm=pixels_per_cm,
            depth_reference_cm=depth_reference_cm,
            depth_reference_px=depth_reference_px,
            road_type=road_type,
            traffic_importance=traffic_importance,
            top_hash=top_hash,
            side_hash=side_hash,
        )
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"YOLO inference failed: {exc}. Ensure the AI module is accessible.",
        )

    assessment = bundle["assessment"]
    scored = bundle["scored"]
    top_infer = bundle["top_infer"]
    side_infer = bundle["side_infer"]
    top_r  = assessment["top_view"]
    side_r = assessment["side_view"]
    comb   = assessment["combined_assessment"]

    return DualAnalysisResponse(
        success=True,
        top_view=TopViewResult(
            detected      = top_r["detected"],
            confidence    = top_r["confidence"],
            measurements  = top_r.get("measurements"),
            image_quality = top_r.get("image_quality"),
            area_class    = top_r.get("area_class"),
            is_placeholder = top_r.get("is_placeholder", True),
        ),
        side_view=SideViewResult(
            detected           = side_r["detected"],
            confidence         = side_r["confidence"],
            depth_cue          = side_r.get("depth_cue"),
            measurement_status = side_r.get("measurement_status"),
            deformation_notes  = side_r.get("deformation_notes"),
            is_placeholder     = side_r.get("is_placeholder", True),
        ),
        combined_assessment=CombinedAssessment(
            severity              = comb["severity"],
            priority_score        = comb["priority_score"],
            priority_category     = comb["priority_category"],
            assessment_quality    = comb["assessment_quality"],
            manual_review_required = comb["manual_review_required"],
            views_disagree        = comb.get("views_disagree", False),
            explanation           = comb["explanation"],
        ),
        top_view_inference_ms  = top_infer.get("inference_time_ms"),
        side_view_inference_ms = side_infer.get("inference_time_ms"),
        model_info             = bundle["model_info"],
        measurements           = scored.get("size"),
        depth                  = scored.get("depth"),
        factors                = scored.get("factors"),
        warnings               = scored.get("warnings"),
        photo_requests         = scored.get("photo_requests"),
        can_submit_with_unknown = True,
        photo_count            = 2 + len(bundle["extras"]),
    )


# ── POST /api/reports/submit-dual ─────────────────────────────────────────────

@router.post(
    "/submit-dual",
    response_model=ReportResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Submit a dual-view pothole complaint",
    description="""
Submit a pothole complaint using both top-view and side-view photographs.

This endpoint:
1. Authenticates the user (optional — anonymous allowed).
2. Validates both images and GPS coordinates.
3. Re-runs YOLO inference on both images (server-side, cannot trust client values).
4. Calculates combined severity and priority score.
5. Runs duplicate detection using the top-view image.
6. Creates the complaint record.

**Form fields:**
- `top_view_image` — top-view photo
- `side_view_image` — side-view photo
- `latitude` / `longitude` — GPS coordinates
- `address` — optional reverse-geocoded address
- `user_confirmed_submission` — true if user confirmed a duplicate warning

**No complaint is created if any mandatory validation fails.**
""",
)
async def submit_dual_report(
    request: Request,
    top_view_image: UploadFile = File(...),
    side_view_image: UploadFile = File(...),
    latitude: float = Form(..., ge=-90.0, le=90.0),
    longitude: float = Form(..., ge=-180.0, le=180.0),
    address: Optional[str] = Form(None),
    user_confirmed_submission: bool = Form(False),
    extra_images: Optional[list[UploadFile]] = File(None),
    road_type: Optional[str] = Form(None),
    traffic_importance: Optional[str] = Form(None),
    reference_length_cm: Optional[float] = Form(None),
    reference_length_px: Optional[float] = Form(None),
    pixels_per_cm: Optional[float] = Form(None),
    depth_reference_cm: Optional[float] = Form(None),
    depth_reference_px: Optional[float] = Form(None),
    db: Session = Depends(get_db),
):
    # ── 1. Validate GPS ─────────────────────────────────────────────────────
    if abs(latitude) < 0.001 and abs(longitude) < 0.001:
        raise HTTPException(422, "Valid GPS coordinates are required.")

    # ── 2. Read images ──────────────────────────────────────────────────────
    top_bytes  = await top_view_image.read()
    side_bytes = await side_view_image.read()

    if not top_bytes:
        raise HTTPException(422, "Top-view image is empty.")
    if not side_bytes:
        raise HTTPException(422, "Side-view image is empty.")

    # ── 3. Same-image check ─────────────────────────────────────────────────
    top_hash  = compute_phash(top_bytes)
    side_hash = compute_phash(side_bytes)
    if top_hash and side_hash and top_hash == side_hash:
        raise HTTPException(
            422,
            "The same image was uploaded for both views. "
            "Please provide two different photographs.",
        )

    # ── 4. Resolve auth user ────────────────────────────────────────────────
    linked_user_id = None
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        try:
            from jose import jwt as _jwt
            from app.config import get_settings as _gs
            _s = _gs()
            payload = _jwt.decode(auth_header[7:], _s.secret_key, algorithms=[_s.algorithm])
            uid_str = payload.get("sub")
            if uid_str:
                import uuid as _uuid
                u = db.query(User).filter(User.id == _uuid.UUID(uid_str)).first()
                if u and u.is_active:
                    linked_user_id = u.id
        except Exception:
            pass

    extra_payloads = await _extra_payloads(extra_images)

    # ── 5–6. YOLO on every photo, then one honest assessment ────────────────
    try:
        bundle = _assess_views(
            top_bytes, side_bytes, [item[0] for item in extra_payloads],
            reference_length_cm=reference_length_cm,
            reference_length_px=reference_length_px,
            pixels_per_cm=pixels_per_cm,
            depth_reference_cm=depth_reference_cm,
            depth_reference_px=depth_reference_px,
            road_type=road_type,
            traffic_importance=traffic_importance,
            top_hash=top_hash,
            side_hash=side_hash,
        )
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(500, f"YOLO inference failed: {exc}")

    assessment = bundle["assessment"]
    scored = bundle["scored"]
    top_infer = bundle["top_infer"]
    side_infer = bundle["side_infer"]

    # ── 7. Duplicate detection (using top-view image) ────────────────────────
    from app.models.pothole_report import DuplicateStatus as DS
    dup_result = check_duplicate(db, top_bytes, latitude, longitude)

    dup_status = DS.NONE
    dup_of = dup_sim = dup_dist = None
    if dup_result.possible_duplicate:
        dup_status = DS.POSSIBLE
        dup_of     = dup_result.existing_report_id
        dup_sim    = dup_result.similarity
        dup_dist   = dup_result.distance_meters

    # ── 8. Save both images ──────────────────────────────────────────────────
    top_ct  = top_view_image.content_type  or "image/jpeg"
    side_ct = side_view_image.content_type or "image/jpeg"
    top_url,  _tw, _th = await save_image_from_bytes(top_bytes,  top_ct,  top_view_image.filename  or "top.jpg")
    side_url, _sw, _sh = await save_image_from_bytes(side_bytes, side_ct, side_view_image.filename or "side.jpg")
    image_rows = [
        {
            "view_role": "top",
            "sort_order": 0,
            "image_url": top_url,
            "inference": top_infer,
            "quality": bundle["top_quality"],
        },
        {
            "view_role": "side",
            "sort_order": 1,
            "image_url": side_url,
            "inference": side_infer,
            "quality": bundle["side_quality"],
        },
    ]
    for index, extra in enumerate(bundle["extras"]):
        extra_url, _, _ = await save_image_from_bytes(extra["bytes"], "image/jpeg", f"extra-{index}.jpg")
        image_rows.append({
            "view_role": "extra",
            "sort_order": 2 + index,
            "image_url": extra_url,
            "inference": extra["inference"],
            "quality": extra["quality"],
        })

    # ── 9. Determine model version ───────────────────────────────────────────
    try:
        from app.services.yolo_inference import get_model_info
        mi = get_model_info()
        mv = mi.get("model_path", "yolov8n") or "yolov8n"
        import os; mv = os.path.basename(mv)
    except Exception:
        mv = "yolov8n"

    # ── 10. Create complaint ─────────────────────────────────────────────────
    report = report_service.create_dual_report(
        db                        = db,
        latitude                  = latitude,
        longitude                 = longitude,
        address                   = address,
        top_view_url              = top_url,
        side_view_url             = side_url,
        top_inference             = top_infer,
        side_inference            = side_infer,
        assessment                = assessment,
        user_id                   = linked_user_id,
        image_hash                = top_hash,
        duplicate_status          = dup_status,
        duplicate_of              = dup_of,
        duplicate_similarity      = dup_sim,
        duplicate_distance_meters = dup_dist,
        duplicate_check_performed = True,
        user_confirmed_submission = user_confirmed_submission,
        model_version             = mv,
        scored                    = scored,
        image_rows                = image_rows,
    )
    return _with_reporter(report, db)


# ── POST /api/reports/ ────────────────────────────────────────────────────────


@router.post(
    "/",
    response_model=ReportResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Submit a new pothole or waste complaint",
    description="""
Submit a pothole or waste complaint from the Android app.

**Common form fields:**
- `image` — JPEG/PNG/WebP photo (max 10 MB)
- `latitude` / `longitude` — GPS coordinates
- `complaint_type` — `POTHOLE` (default, backward compatible) or `WASTE`
- `user_confirmed_submission` — true when user clicked "Submit Anyway" on a duplicate warning

**Pothole fields (required when `complaint_type=POTHOLE`):**
- `confidence`, `bbox_x`, `bbox_y`, `bbox_width`, `bbox_height`, `image_width`, `image_height`, `detected_at`

**Waste fields (used when `complaint_type=WASTE`):**
- `waste_category` — `Hazardous`, `Non-Recyclable`, `Organic`, or `Recyclable`
- `waste_confidence`, `waste_probabilities` (optional JSON), `waste_manual_override`
""",
)
async def submit_report(
    request: Request,
    image: UploadFile = File(..., description="Complaint photo (JPEG/PNG/WebP, max 10 MB)"),
    latitude: float = Form(..., ge=-90.0, le=90.0, description="GPS latitude"),
    longitude: float = Form(..., ge=-180.0, le=180.0, description="GPS longitude"),
    address: Optional[str] = Form(None, description="Human-readable address (optional)"),
    complaint_type: str = Form("POTHOLE", description="Complaint domain: POTHOLE or WASTE"),
    waste_category: Optional[str] = Form(None, description="Waste category when complaint_type=WASTE"),
    waste_confidence: Optional[float] = Form(None, ge=0.0, le=1.0, description="Waste prediction confidence"),
    waste_probabilities: Optional[str] = Form(None, description="JSON dict of 4 waste class probabilities"),
    waste_manual_override: bool = Form(False, description="True if user selected/overrode waste category"),
    confidence: Optional[float] = Form(None, ge=0.0, le=1.0, description="AI confidence score (0-1)"),
    bbox_x: Optional[float] = Form(None, ge=0.0, le=1.0, description="BBox left-x normalised"),
    bbox_y: Optional[float] = Form(None, ge=0.0, le=1.0, description="BBox top-y normalised"),
    bbox_width: Optional[float] = Form(None, gt=0.0, le=1.0, description="BBox width normalised"),
    bbox_height: Optional[float] = Form(None, gt=0.0, le=1.0, description="BBox height normalised"),
    image_width: Optional[int] = Form(None, gt=0, le=16000, description="Image width in pixels"),
    image_height: Optional[int] = Form(None, gt=0, le=16000, description="Image height in pixels"),
    detected_at: Optional[datetime] = Form(None, description="When detection ran (ISO 8601)"),
    raw_detections: Optional[str] = Form(None, description="Raw AI JSON output (stringified)"),
    model_version: Optional[str] = Form(None, description="AI model version"),
    inference_time_ms: Optional[float] = Form(None, ge=0, description="Inference time (ms)"),
    user_confirmed_submission: bool = Form(False, description="User confirmed despite duplicate warning"),
    db: Session = Depends(get_db),
):
    from datetime import timezone as _tz
    from app.models.pothole_report import ComplaintType
    from app.services.waste_inference import WASTE_CLASSES

    norm_type = (complaint_type or "POTHOLE").strip().upper()
    if norm_type not in ("POTHOLE", "WASTE"):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="complaint_type must be 'POTHOLE' or 'WASTE'",
        )

    if norm_type == "POTHOLE":
        missing = [
            name for name, val in (
                ("confidence", confidence),
                ("bbox_x", bbox_x),
                ("bbox_y", bbox_y),
                ("bbox_width", bbox_width),
                ("bbox_height", bbox_height),
                ("image_width", image_width),
                ("image_height", image_height),
                ("detected_at", detected_at),
            )
            if val is None
        ]
        if missing:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Missing required pothole fields: {missing}",
            )
    else:
        if not waste_category or waste_category not in WASTE_CLASSES:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"waste_category must be one of: {list(WASTE_CLASSES)}",
            )

    # ── Resolve optional user from Authorization header ─────────────────────
    linked_user_id = None
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        try:
            from jose import JWTError
            from jose import jwt as _jwt
            from app.config import get_settings as _gs
            _s = _gs()
            payload = _jwt.decode(auth_header[7:], _s.secret_key, algorithms=[_s.algorithm])
            user_id_str = payload.get("sub")
            if user_id_str:
                import uuid as _uuid
                u = db.query(User).filter(User.id == _uuid.UUID(user_id_str)).first()
                if u and u.is_active:
                    linked_user_id = u.id
        except Exception:
            pass  # anonymous submission if token invalid/missing

    # ── Read image bytes for pHash (before save) ────────────────────────────
    image_bytes = await image.read()

    # ── Compute pHash for this image ────────────────────────────────────────
    image_hash = compute_phash(image_bytes)

    # ── Server-side duplicate check (scoped by complaint_type) ──────────────
    from io import BytesIO
    from app.models.pothole_report import DuplicateStatus as DS
    dup_result = check_duplicate(db, image_bytes, latitude, longitude, complaint_type=norm_type)

    dup_status = DS.NONE
    dup_of = None
    dup_sim = None
    dup_dist = None
    dup_checked = True

    if dup_result.possible_duplicate:
        dup_status = DS.POSSIBLE
        dup_of = dup_result.existing_report_id
        dup_sim = dup_result.similarity
        dup_dist = dup_result.distance_meters

    # ── Save image to disk ──────────────────────────────────────────────────
    # Use bytes-based helper to avoid UploadFile.content_type setter restriction
    content_type = image.content_type or "image/jpeg"
    default_filename = "waste.jpg" if norm_type == "WASTE" else "pothole.jpg"
    image_url, actual_w, actual_h = await save_image_from_bytes(
        image_bytes, content_type, image.filename or default_filename
    )

    eff_w = image_width if (image_width and image_width > 0) else actual_w
    eff_h = image_height if (image_height and image_height > 0) else actual_h

    raw_det = None
    if raw_detections:
        try:
            raw_det = json.loads(raw_detections)
        except (json.JSONDecodeError, ValueError):
            raw_det = {"raw": raw_detections}

    parsed_probs = None
    if waste_probabilities:
        try:
            loaded_probs = json.loads(waste_probabilities)
            if isinstance(loaded_probs, dict):
                parsed_probs = {str(k): float(v) for k, v in loaded_probs.items()}
        except (json.JSONDecodeError, ValueError, TypeError):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="waste_probabilities must be valid JSON mapping class names to floats",
            )

    eff_conf = (
        waste_confidence
        if (norm_type == "WASTE" and waste_confidence is not None)
        else (confidence if confidence is not None else 0.0)
    )
    eff_detected_at = detected_at or datetime.now(_tz.utc)
    eff_model = model_version or ("waste_mobilenetv2_h5" if norm_type == "WASTE" else "yolov8n")

    data = ReportCreate(
        latitude=latitude,
        longitude=longitude,
        address=address,
        confidence=eff_conf,
        bbox_x=bbox_x if bbox_x is not None else 0.0,
        bbox_y=bbox_y if bbox_y is not None else 0.0,
        bbox_width=bbox_width if bbox_width is not None else 0.0,
        bbox_height=bbox_height if bbox_height is not None else 0.0,
        image_width=eff_w,
        image_height=eff_h,
        detected_at=eff_detected_at,
        raw_detections=raw_det,
        model_version=eff_model,
        inference_time_ms=inference_time_ms,
        user_confirmed_submission=user_confirmed_submission,
        complaint_type=ComplaintType(norm_type),
        waste_category=waste_category if norm_type == "WASTE" else None,
        waste_confidence=waste_confidence if norm_type == "WASTE" else None,
        waste_probabilities=parsed_probs if norm_type == "WASTE" else None,
        waste_manual_override=waste_manual_override if norm_type == "WASTE" else False,
    )

    report = report_service.create_report(
        db=db,
        data=data,
        image_url=image_url,
        image_width=eff_w,
        image_height=eff_h,
        user_id=linked_user_id,
        image_hash=image_hash,
        duplicate_status=dup_status,
        duplicate_of=dup_of,
        duplicate_similarity=dup_sim,
        duplicate_distance_meters=dup_dist,
        duplicate_check_performed=dup_checked,
    )
    return _with_reporter(report, db)


# ── GET /api/reports/map ──────────────────────────────────────────────────────

@router.get(
    "/map",
    response_model=list[MapMarkerResponse],
    summary="Get map markers",
    description="Returns lightweight report data (id, lat, lng, severity, priority) for map rendering. No auth required.",
)
def get_map_markers(
    severity: Optional[str] = Query(None, description="Filter by severity: low|medium|high"),
    report_status: Optional[str] = Query(None, alias="status", description="Filter by status"),
    complaint_type: Optional[str] = Query(None, description="Filter: POTHOLE | WASTE | ALL"),
    waste_category: Optional[str] = Query(None, description="Filter by waste category"),
    db: Session = Depends(get_db),
):
    return report_service.get_map_reports(
        db,
        severity=severity,
        status=report_status,
        complaint_type=complaint_type,
        waste_category=waste_category,
    )


# ── GET /api/reports/ ─────────────────────────────────────────────────────────

@router.get(
    "/",
    response_model=PaginatedReports,
    summary="List all reports",
    description="Returns paginated pothole and waste reports. Supports filtering by severity, status, priority, complaint_type, and waste_category.",
)
def list_reports(
    severity: Optional[str] = Query(None, description="Filter: low | medium | high"),
    report_status: Optional[str] = Query(None, alias="status", description="Filter by status"),
    priority: Optional[str] = Query(None, description="Filter: low | medium | high"),
    complaint_type: Optional[str] = Query(None, description="Filter: POTHOLE | WASTE | ALL"),
    waste_category: Optional[str] = Query(None, description="Filter: Hazardous | Non-Recyclable | Organic | Recyclable"),
    search: Optional[str] = Query(None, description="Match complaint id, address, or waste category"),
    sort: str = Query("latest", description="latest or priority"),
    page: int = Query(1, ge=1, description="Page number (1-indexed)"),
    page_size: int = Query(20, ge=1, le=100, description="Results per page (max 100)"),
    db: Session = Depends(get_db),
):
    if sort not in ("latest", "priority"):
        raise HTTPException(status_code=422, detail="sort must be latest or priority")
    total, items = report_service.get_reports(
        db,
        severity=severity,
        status=report_status,
        priority=priority,
        complaint_type=complaint_type,
        waste_category=waste_category,
        search=search,
        sort=sort,
        page=page,
        page_size=page_size,
    )
    pages = math.ceil(total / page_size) if page_size else 1
    enriched = [_with_reporter(r, db) for r in items]
    return PaginatedReports(total=total, page=page, page_size=page_size, pages=pages, items=enriched)


# ── GET /api/reports/{id} ─────────────────────────────────────────────────────

@router.get(
    "/{report_id}",
    response_model=ReportDetailResponse,
    summary="Get report details",
    description="Returns full report including status audit history. No auth required for Phase 2 testing.",
)
def get_report(
    report_id: uuid.UUID = Path(..., description="Report UUID"),
    db: Session = Depends(get_db),
):
    report = report_service.get_report_by_id(db, report_id)
    data = _with_reporter(report, db)
    from app.schemas.pothole_report import StatusHistoryItem
    data["status_history"] = [
        StatusHistoryItem.model_validate(h).model_dump()
        for h in report.status_history
    ]

    # ── Inject current assignment info (for admin approve/reject + after-image) ─
    try:
        from app.models.worker_assignment import WorkerAssignment
        from app.models.worker import Worker
        asgn = (
            db.query(WorkerAssignment)
            .filter(
                WorkerAssignment.complaint_id == report.id,
                WorkerAssignment.is_current == True,
            )
            .first()
        )
        if asgn:
            worker = db.query(Worker).filter(Worker.id == asgn.worker_id).first()
            data["assignment"] = {
                "assignment_id":    str(asgn.id),
                "status":           asgn.status.value,
                "worker_id":        worker.worker_id if worker else None,
                "worker_name":      worker.full_name if worker else None,
                "assigned_at":      asgn.assigned_at.isoformat() if asgn.assigned_at else None,
                "started_at":       asgn.started_at.isoformat() if asgn.started_at else None,
                "completed_at":     asgn.completed_at.isoformat() if asgn.completed_at else None,
                "after_image_url":  asgn.after_image_url,
                "completion_notes": asgn.completion_notes,
                "rejection_reason": asgn.rejection_reason,
            }
        else:
            data["assignment"] = None
    except Exception:
        data["assignment"] = None

    return data



# ── PUT /api/reports/{id}/status  (+ PATCH alias) ────────────────────────────

def _do_status_update(
    report_id: uuid.UUID,
    update: StatusUpdate,
    db: Session,
    current_user: User,
) -> ReportResponse:
    """Shared logic for PUT and PATCH status update."""
    return report_service.update_report_status(
        db, report_id, update, changed_by_id=current_user.id
    )


@router.put(
    "/{report_id}/status",
    response_model=ReportResponse,
    summary="Update report status (PUT)",
    description="""
Update the workflow status of a report. **Requires admin JWT.**

Valid status values: `pending` → `verified` → `assigned` → `in_progress` → `resolved`

Every change is recorded in the status history audit log.
""",
)
def update_status_put(
    report_id: uuid.UUID = Path(..., description="Report UUID"),
    update: StatusUpdate = ...,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    return _do_status_update(report_id, update, db, current_user)


@router.patch(
    "/{report_id}/status",
    response_model=ReportResponse,
    summary="Update report status (PATCH)",
    description="Alias for PUT /{report_id}/status. **Requires admin JWT.**",
)
def update_status_patch(
    report_id: uuid.UUID = Path(..., description="Report UUID"),
    update: StatusUpdate = ...,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    return _do_status_update(report_id, update, db, current_user)


# ── PUT /api/reports/{id}/duplicate ──────────────────────────────────────────

@router.put(
    "/{report_id}/duplicate",
    response_model=ReportResponse,
    summary="Confirm or reject a duplicate report (admin)",
    description="""
Admin action to resolve a possible duplicate flag.

- `action = "confirm"` → marks `duplicate_status = CONFIRMED` (report kept, flagged)
- `action = "reject"`  → marks `duplicate_status = REJECTED`  (report is a valid unique submission)

The report is **never deleted** by this action — kept for audit and history.
**Requires admin JWT.**
""",
)
def admin_set_duplicate(
    report_id: uuid.UUID = Path(..., description="Report UUID"),
    body: DuplicateAction = ...,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    report = report_service.confirm_duplicate(
        db,
        report_id=report_id,
        action=body.action,
        reason=body.reason,
        changed_by_id=current_user.id,
    )
    return _with_reporter(report, db)


# ── DELETE /api/reports/{id} ──────────────────────────────────────────────────

@router.delete(
    "/{report_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a report",
    description="Permanently deletes a report and its uploaded image from disk. **Requires admin JWT.**",
)
def delete_report(
    report_id: uuid.UUID = Path(..., description="Report UUID"),
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    report_service.delete_report(db, report_id)


# ── PUT /api/reports/{id}/override ────────────────────────────────────────────

@router.put(
    "/{report_id}/override",
    response_model=ReportDetailResponse,
    summary="Admin: override AI-assessed severity and/or priority",
    description="""
Override the AI-generated severity and/or priority score for a report.

- Keeps the original AI assessment in `combined_severity` and `priority_score`.
- Records the admin's decision in `admin_verified_severity` and `admin_override_priority`.
- `manual_review_required` is cleared after a successful override.
- An audit trail entry is written to the status history.

**Requires admin JWT.**
""",
)
def override_assessment(
    report_id: uuid.UUID = Path(..., description="Report UUID"),
    body: AdminSeverityOverride = ...,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    report = report_service.admin_override_assessment(
        db             = db,
        report_id      = report_id,
        severity       = body.severity,
        priority_score = body.priority_score,
        reason         = body.reason,
        changed_by_id  = current_user.id,
    )
    return _with_reporter(report, db)
