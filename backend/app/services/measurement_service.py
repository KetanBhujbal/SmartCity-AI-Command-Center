"""
Honest size and depth assessment for one pothole complaint.

Rules:
- One complaint, many photos. Extra photos are evidence, not extra potholes.
- Length, width, and area come from the top-view detection box.
- Centimetres are reported only when the caller supplies camera calibration
  (pixels_per_cm) or a known reference (reference_length_cm and reference_length_px).
- Depth in centimetres is reported only when a side-view reference scale is
  supplied. A normal RGB photo alone does not produce a depth number.
- AI confidence is shown as detection certainty. It is not severity.
"""
from __future__ import annotations

import io
from typing import Optional

MAX_PHOTOS = 5
_BLURRY_EDGE_VARIANCE = 80.0


def sharpness_score(image_bytes: bytes) -> float:
    """Edge-energy variance. Low values mean the photo is blurry."""
    try:
        from PIL import Image, ImageFilter
        img = Image.open(io.BytesIO(image_bytes)).convert("L")
        img.thumbnail((320, 320))
        edges = img.filter(ImageFilter.FIND_EDGES)
        hist = edges.histogram()
        total = sum(hist) or 1
        mean = sum(i * hist[i] for i in range(256)) / total
        return sum(hist[i] * (i - mean) ** 2 for i in range(256)) / total
    except Exception:
        return 0.0


def quality_from_bytes(image_bytes: bytes, inference: dict) -> dict:
    score = sharpness_score(image_bytes)
    blurry = score < _BLURRY_EDGE_VARIANCE
    x = float(inference.get("bbox_x_norm") or 0)
    y = float(inference.get("bbox_y_norm") or 0)
    w = float(inference.get("bbox_w_norm") or 0)
    h = float(inference.get("bbox_h_norm") or 0)
    touches_edge = inference.get("detected") and (
        x <= 0.02 or y <= 0.02 or (x + w) >= 0.98 or (y + h) >= 0.98
    )
    conf = float(inference.get("confidence") or 0)
    partly_hidden = bool(touches_edge or (inference.get("detected") and conf < 0.40))
    if not inference.get("detected"):
        quality = "unknown"
    elif blurry:
        quality = "blurry"
    elif partly_hidden:
        quality = "partial"
    else:
        quality = "good"
    return {
        "sharpness": round(score, 1),
        "blurry": blurry,
        "partially_obscured": partly_hidden,
        "image_quality": quality,
    }


def _positive(value: Optional[float]) -> Optional[float]:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None


def estimate_plan_size(
    top_inference: dict,
    *,
    reference_length_cm: Optional[float] = None,
    reference_length_px: Optional[float] = None,
    pixels_per_cm: Optional[float] = None,
) -> dict:
    """Top-view length, width, and area. Centimetres only with a real scale."""
    detected = bool(top_inference.get("detected"))
    length_px = int(top_inference.get("bbox_width_px") or 0)
    width_px = int(top_inference.get("bbox_height_px") or 0)
    empty = {
        "length_px": None,
        "width_px": None,
        "area_px": None,
        "length_cm": None,
        "width_cm": None,
        "area_cm2": None,
        "measurement_unit": "unknown",
        "measurement_method": None,
        "measurement_confidence": 0.0,
        "note": "Top view did not produce a detection box, so size is unknown.",
    }
    if not detected or length_px <= 0 or width_px <= 0:
        return empty

    scale = _positive(pixels_per_cm)
    method = "pixel_only"
    confidence = 0.35
    if scale:
        method = "calibration"
        confidence = 0.70
    else:
        ref_cm = _positive(reference_length_cm)
        ref_px = _positive(reference_length_px)
        if ref_cm and ref_px:
            scale = ref_px / ref_cm
            method = "reference"
            confidence = 0.55

    result = {
        "length_px": length_px,
        "width_px": width_px,
        "area_px": length_px * width_px,
        "length_cm": None,
        "width_cm": None,
        "area_cm2": None,
        "measurement_unit": "px",
        "measurement_method": method if scale else "pixel_only",
        "measurement_confidence": confidence,
        "note": (
            "Length and width are the detection box in pixels. "
            "This is not a real-world measurement."
        ),
    }
    if scale:
        length_cm = length_px / scale
        width_cm = width_px / scale
        result.update({
            "length_cm": round(length_cm, 2),
            "width_cm": round(width_cm, 2),
            "area_cm2": round(length_cm * width_cm, 2),
            "measurement_unit": "cm",
            "measurement_method": method,
            "note": (
                "Centimetres use the supplied reference or calibration on the "
                "top-view detection box. The box is the detector outline, not a survey."
            ),
        })
    return result


def estimate_depth(
    side_inference: dict,
    *,
    depth_reference_cm: Optional[float] = None,
    depth_reference_px: Optional[float] = None,
) -> dict:
    """
    Depth stays unknown unless the caller supplies a side-view reference scale.
    The RGB photo by itself is not turned into a depth number.
    """
    unknown = {
        "depth_cm": None,
        "depth_status": "unknown",
        "depth_note": "Unknown / Requires Additional Measurement",
        "depth_confidence": 0.0,
    }
    ref_cm = _positive(depth_reference_cm)
    ref_px = _positive(depth_reference_px)
    height_px = int(side_inference.get("bbox_height_px") or 0)
    if not (ref_cm and ref_px and side_inference.get("detected") and height_px > 0):
        return unknown
    depth_cm = height_px * (ref_cm / ref_px)
    return {
        "depth_cm": round(depth_cm, 2),
        "depth_status": "measured",
        "depth_note": (
            "Approximate visible side profile scaled by the supplied reference. "
            "Not a surveyed cavity depth."
        ),
        "depth_confidence": 0.45,
    }


def _severity_from_size(size: dict, top_inference: dict) -> str:
    if size.get("measurement_unit") == "cm" and size.get("area_cm2"):
        area = size["area_cm2"]
        if area < 100:
            return "LOW"
        if area < 400:
            return "MEDIUM"
        return "HIGH"
    ratio = float(top_inference.get("area_ratio") or 0)
    if not top_inference.get("detected") or ratio <= 0:
        return "LOW"
    if ratio < 0.05:
        return "LOW"
    if ratio < 0.15:
        return "MEDIUM"
    return "HIGH"


def _raise(severity: str) -> str:
    return {"LOW": "MEDIUM", "MEDIUM": "HIGH", "HIGH": "HIGH"}.get(severity, "LOW")


def build_photo_requests(
    *,
    top_quality: dict,
    side_quality: dict,
    top_inference: dict,
    side_inference: dict,
    size: dict,
    depth: dict,
    photo_count: int,
) -> list[dict]:
    requests = []

    def add(view: str, reason: str) -> None:
        if photo_count >= MAX_PHOTOS:
            return
        if any(item["view"] == view and item["reason"] == reason for item in requests):
            return
        requests.append({"view": view, "reason": reason})

    if top_quality.get("blurry"):
        add("top", "The top view looks blurry. Retake it so the outline is sharp.")
    if side_quality.get("blurry"):
        add("side", "The side view looks blurry. Retake it from a low angle.")
    if not top_inference.get("detected"):
        add("top", "No pothole was detected in the top view. A clearer overhead photo is needed.")
    if not side_inference.get("detected"):
        add("side", "No pothole was detected in the side view. A clearer side photo is needed.")
    if top_quality.get("partially_obscured"):
        add("top", "The pothole looks cut off or only partly visible in the top view.")
    if side_quality.get("partially_obscured"):
        add("side", "The pothole looks cut off or only partly visible in the side view.")
    if size.get("measurement_unit") != "cm":
        add(
            "top",
            "Centimetre length and width need a ruler in the top photo, or a camera calibration (pixels per centimetre).",
        )
    if depth.get("depth_status") != "measured":
        add(
            "side",
            "Depth is unknown. Include a known-size reference in the side photo, or measure depth separately.",
        )
    top_seen = bool(top_inference.get("detected"))
    side_seen = bool(side_inference.get("detected"))
    if top_seen != side_seen:
        missing = "side" if top_seen else "top"
        add(missing, "The two views disagree. One shows a pothole and the other does not.")
    return requests


def score_complaint(
    *,
    top_inference: dict,
    side_inference: dict,
    size: dict,
    depth: dict,
    road_type: Optional[str],
    traffic_importance: Optional[str],
    top_quality: dict,
    side_quality: dict,
    photo_count: int,
) -> dict:
    """Severity from size (and measured depth). Priority also uses road and traffic."""
    severity = _severity_from_size(size, top_inference)
    if depth.get("depth_status") == "measured" and (depth.get("depth_cm") or 0) >= 5:
        severity = _raise(severity)

    road = (road_type or "").strip().lower()
    traffic = (traffic_importance or "").strip().lower()
    road_score = {"highway": 1.0, "arterial": 0.7, "collector": 0.4, "residential": 0.2}.get(road, 0.0)
    traffic_score = {"high": 1.0, "medium": 0.5, "low": 0.2}.get(traffic, 0.0)
    sev_score = {"LOW": 0.0, "MEDIUM": 0.5, "HIGH": 1.0}[severity]
    if size.get("measurement_unit") == "cm" and size.get("area_cm2"):
        size_score = min(size["area_cm2"] / 800.0, 1.0)
    else:
        size_score = min(float(top_inference.get("area_ratio") or 0) / 0.20, 1.0)
    confs = []
    if top_inference.get("detected"):
        confs.append(float(top_inference.get("confidence") or 0))
    if side_inference.get("detected"):
        confs.append(float(side_inference.get("confidence") or 0))
    reliability = (sum(confs) / len(confs)) if confs else 0.0

    score = round((
        sev_score * 0.50
        + size_score * 0.20
        + road_score * 0.15
        + traffic_score * 0.15
    ) * 100 + reliability * 0.0, 1)
    # Reliability is displayed, not added into the score, so confidence cannot
    # raise severity or priority by itself. A small reliability note is kept
    # in the factors list.
    if severity == "HIGH" and (road == "highway" or traffic == "high"):
        category = "CRITICAL PRIORITY"
        score = max(score, 80.0)
    elif score >= 60:
        category = "HIGH PRIORITY"
    elif score >= 35:
        category = "MEDIUM PRIORITY"
    else:
        category = "LOW PRIORITY"

    warnings = []
    if size.get("measurement_unit") != "cm":
        warnings.append("Length, width, and area are pixel estimates, not centimetres.")
    if depth.get("depth_status") != "measured":
        warnings.append("Depth: Unknown / Requires Additional Measurement.")
    if top_quality.get("blurry") or side_quality.get("blurry"):
        warnings.append("At least one photo looks blurry.")
    if not top_inference.get("detected") and not side_inference.get("detected"):
        warnings.append("No pothole was detected. Severity is provisional and needs review.")
    if photo_count >= MAX_PHOTOS and depth.get("depth_status") != "measured":
        warnings.append(
            "Five photos are already attached. Depth still needs a reference or a separate measurement. "
            "You can submit with depth unknown."
        )

    factors = [
        {
            "factor": "Top-view size",
            "value": _size_label(size, top_inference),
            "effect": f"sets severity to {severity}",
        },
        {
            "factor": "Depth",
            "value": depth.get("depth_note"),
            "effect": "raises severity one step only when a reference scale was supplied and depth is at least 5 cm"
            if depth.get("depth_status") == "measured" else "not used",
        },
        {
            "factor": "AI confidence",
            "value": f"{reliability:.0%} detection certainty",
            "effect": "not used as severity",
        },
        {
            "factor": "Road type",
            "value": road or "not supplied",
            "effect": "raises priority on arterial and highway roads" if road_score else "no priority change",
        },
        {
            "factor": "Traffic importance",
            "value": traffic or "not supplied",
            "effect": "raises priority when traffic is high" if traffic_score >= 1 else "no priority change",
        },
    ]
    requests = build_photo_requests(
        top_quality=top_quality,
        side_quality=side_quality,
        top_inference=top_inference,
        side_inference=side_inference,
        size=size,
        depth=depth,
        photo_count=photo_count,
    )
    quality = "HIGH"
    if warnings:
        quality = "MEDIUM"
    if not top_inference.get("detected"):
        quality = "REVIEW REQUIRED"
    needs_review = (
        quality == "REVIEW REQUIRED"
        or bool(top_inference.get("detected")) != bool(side_inference.get("detected"))
        or bool(top_quality.get("blurry") or side_quality.get("blurry"))
    )

    explanation = " ".join([
        factors[0]["value"],
        factors[1]["value"],
        f"Combined severity: {severity}. Priority: {score:.0f}/100 ({category}).",
        "AI confidence is how sure the model is that it saw a pothole. It is not the severity.",
        *warnings,
    ])
    return {
        "severity": severity,
        "priority_score": score,
        "priority_category": category,
        "assessment_quality": quality,
        "manual_review_required": needs_review,
        "road_type": (road_type or "").strip().lower() or None,
        "traffic_importance": (traffic_importance or "").strip().lower() or None,
        "measurement_confidence": min(
            float(size.get("measurement_confidence") or 0),
            float(depth.get("depth_confidence") or 1),
        ) if depth.get("depth_status") == "measured" else float(size.get("measurement_confidence") or 0),
        "views_disagree": bool(top_inference.get("detected")) != bool(side_inference.get("detected")),
        "explanation": explanation,
        "factors": factors,
        "warnings": warnings,
        "photo_requests": requests,
        "can_submit_with_unknown": True,
        "size": size,
        "depth": depth,
    }


def _size_label(size: dict, top_inference: dict) -> str:
    if not top_inference.get("detected"):
        return "Top view: pothole not detected, so size is unknown."
    if size.get("measurement_unit") == "cm":
        return (
            f"Top view: about {size['length_cm']} cm by {size['width_cm']} cm "
            f"({size['area_cm2']} cm²) using {size['measurement_method']}."
        )
    return (
        f"Top view: detection box {size.get('length_px')} px by {size.get('width_px')} px "
        f"(area ratio {float(top_inference.get('area_ratio') or 0):.3f}). "
        "Approximate pixels only, not centimetres."
    )
