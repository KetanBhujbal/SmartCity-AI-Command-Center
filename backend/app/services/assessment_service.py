"""
assessment_service.py — Two-photo combined severity assessment and priority scoring.

DESIGN PRINCIPLES (read before editing):
  1. Detection confidence ≠ pothole severity.
     Confidence = how certain the model is it saw a pothole.
     Severity   = how bad the pothole physically appears to be.

  2. Bounding-box pixels ≠ real-world metres.
     We label all size estimates as pixel-based. We do NOT report physical
     depth in centimetres from a single RGB photo.

  3. Side-view depth cues are visual estimates ONLY.
     Categories: low | moderate | high | unavailable.

  4. All scoring weights are CONFIGURABLE from Settings (env vars).
     Do not hardcode final multipliers here; use the settings object.

  5. If evidence is insufficient, mark as REVIEW REQUIRED.
     Do NOT fabricate a severity when confidence is too low.

  6. The two views may be unreliable independently; they should agree or
     trigger manual review.

OUTPUT SCHEMA (returned dict):
  top_view:
    detected          bool
    confidence        float
    measurements      dict (bbox px, area_ratio, etc.)
    image_quality     str  (good | poor | unknown)
    partially_obscured bool
  side_view:
    detected          bool
    confidence        float
    depth_cue         str  (low | moderate | high | unavailable)
    measurement_status str (visual_estimate | insufficient | not_detected)
    deformation_notes  str
  combined:
    severity          str  (LOW | MEDIUM | HIGH)
    priority_score    float (0–100)
    priority_category str
    assessment_quality str
    manual_review_required bool
    explanation       str
    views_disagree    bool
"""
from __future__ import annotations

import logging
from typing import Optional

log = logging.getLogger(__name__)


# ── Configurable scoring weights (read from Settings on first call) ────────────

_WEIGHTS_CACHE: Optional[dict] = None


def _get_weights() -> dict:
    """
    Return configurable scoring weights from app settings.
    Falls back to provisional defaults if settings unavailable.

    Weights (must sum to 1.0 for a 0–100 score):
      combined_severity_weight:  0.50  (50%)
      surface_area_weight:       0.25  (25%)
      depth_cue_weight:          0.15  (15%)
      reliability_weight:        0.10  (10%)

    All configurable via env vars:
      ASSESSMENT_SEVERITY_WEIGHT
      ASSESSMENT_AREA_WEIGHT
      ASSESSMENT_DEPTH_WEIGHT
      ASSESSMENT_RELIABILITY_WEIGHT

    Priority category thresholds (configurable):
      PRIORITY_SCORE_LOW_MAX:      29
      PRIORITY_SCORE_MEDIUM_MAX:   59
      PRIORITY_SCORE_HIGH_MAX:     79
    """
    global _WEIGHTS_CACHE
    if _WEIGHTS_CACHE is not None:
        return _WEIGHTS_CACHE

    try:
        from app.config import get_settings
        s = get_settings()
        _WEIGHTS_CACHE = {
            "severity_weight":    getattr(s, "assessment_severity_weight",    0.50),
            "area_weight":        getattr(s, "assessment_area_weight",        0.25),
            "depth_weight":       getattr(s, "assessment_depth_weight",       0.15),
            "reliability_weight": getattr(s, "assessment_reliability_weight", 0.10),
            "low_max":            getattr(s, "priority_score_low_max",        29.0),
            "medium_max":         getattr(s, "priority_score_medium_max",     59.0),
            "high_max":           getattr(s, "priority_score_high_max",       79.0),
            # Confidence threshold below which we flag low quality
            "min_confidence":     getattr(s, "assessment_min_confidence",     0.30),
        }
    except Exception:
        _WEIGHTS_CACHE = {
            "severity_weight": 0.50, "area_weight": 0.25,
            "depth_weight": 0.15, "reliability_weight": 0.10,
            "low_max": 29.0, "medium_max": 59.0, "high_max": 79.0,
            "min_confidence": 0.30,
        }
    return _WEIGHTS_CACHE


# ── Top-view analysis ─────────────────────────────────────────────────────────

def analyse_top_view(inference_result: dict) -> dict:
    """
    Classify top-view YOLO inference output.

    Parameters
    ----------
    inference_result : output of yolo_inference.run_inference_on_bytes()

    Returns
    -------
    dict with:
      detected, confidence, measurements (bbox px + area_ratio + norm bbox),
      image_quality, area_class (small|medium|large), is_placeholder
    """
    if inference_result.get("error"):
        return {
            "detected":         False,
            "confidence":       0.0,
            "measurements":     {},
            "image_quality":    "unknown",
            "area_class":       "unknown",
            "is_placeholder":   True,
            "error":            inference_result["error"],
        }

    detected = inference_result.get("detected", False)
    conf     = inference_result.get("confidence", 0.0)
    area     = inference_result.get("area_ratio", 0.0)
    w_px     = inference_result.get("bbox_width_px", 0)
    h_px     = inference_result.get("bbox_height_px", 0)
    img_w    = inference_result.get("image_width", 0)
    img_h    = inference_result.get("image_height", 0)

    # Image quality heuristic: low confidence + small bbox = possibly poor image
    quality = "good"
    if not detected:
        quality = "unknown"
    elif conf < 0.35:
        quality = "poor"

    # Area classification based on area_ratio
    if not detected or area == 0:
        area_class = "not_detected"
    elif area < 0.04:
        area_class = "small"
    elif area < 0.12:
        area_class = "medium"
    else:
        area_class = "large"

    measurements = {
        "bbox_width_px":  w_px,
        "bbox_height_px": h_px,
        "area_ratio":     round(area, 6),
        "bbox_x_norm":    inference_result.get("bbox_x_norm", 0.0),
        "bbox_y_norm":    inference_result.get("bbox_y_norm", 0.0),
        "bbox_w_norm":    inference_result.get("bbox_w_norm", 0.0),
        "bbox_h_norm":    inference_result.get("bbox_h_norm", 0.0),
        "image_width":    img_w,
        "image_height":   img_h,
        # NOTE: these are pixel-based measurements only, NOT real-world metres
        "measurement_note": "Pixel-based estimates only. Not converted to real-world dimensions.",
    }

    return {
        "detected":       detected,
        "confidence":     round(conf, 4),
        "measurements":   measurements,
        "image_quality":  quality,
        "area_class":     area_class,
        "is_placeholder": inference_result.get("is_placeholder", True),
        "error":          None,
    }


# ── Side-view analysis ────────────────────────────────────────────────────────

def analyse_side_view(inference_result: dict) -> dict:
    """
    Classify side-view YOLO inference output into depth cue levels.

    Depth cues are derived from the bounding-box aspect ratio and area
    from the side-view image. This is a VISUAL ESTIMATE, not a physical
    depth measurement.

    Logic:
    - If not detected: depth_cue = unavailable
    - bbox_h / bbox_w ratio indicates depth relative to width:
        < 0.25 → low (shallow-looking, thin profile)
        0.25–0.50 → moderate
        > 0.50 → high (deep-looking, tall profile in side view)
    - Area also contributes: large area in side view = more deformation.

    Returns
    -------
    dict with:
      detected, confidence, depth_cue (low|moderate|high|unavailable),
      measurement_status, deformation_notes, is_placeholder
    """
    if inference_result.get("error"):
        return {
            "detected":           False,
            "confidence":         0.0,
            "depth_cue":          "unavailable",
            "measurement_status": "error",
            "deformation_notes":  "Side-view analysis failed due to an error.",
            "is_placeholder":     True,
            "error":              inference_result["error"],
        }

    detected = inference_result.get("detected", False)
    conf     = inference_result.get("confidence", 0.0)
    area     = inference_result.get("area_ratio", 0.0)
    w_norm   = inference_result.get("bbox_w_norm", 0.0)
    h_norm   = inference_result.get("bbox_h_norm", 0.0)

    if not detected or conf < 0.20:
        return {
            "detected":           False,
            "confidence":         round(conf, 4),
            "depth_cue":          "unavailable",
            "measurement_status": "not_detected",
            "deformation_notes":  (
                "Pothole not detected in side view with sufficient confidence. "
                "Depth cue assessment unavailable."
            ),
            "is_placeholder":     inference_result.get("is_placeholder", True),
            "error":              None,
        }

    # Aspect ratio of the bbox in the side view
    aspect = h_norm / w_norm if w_norm > 0 else 0.0

    # Depth cue classification — VISUAL ESTIMATE ONLY
    if aspect >= 0.55 or area >= 0.10:
        depth_cue = "high"
        notes = (
            "Side view shows a tall bounding profile and/or large visible area, "
            "suggesting substantial road-surface deformation. "
            "(Visual estimate — not a physical depth measurement.)"
        )
    elif aspect >= 0.25 or area >= 0.04:
        depth_cue = "moderate"
        notes = (
            "Side view shows a moderate profile relative to width, "
            "consistent with moderate apparent depth. "
            "(Visual estimate — not a physical depth measurement.)"
        )
    else:
        depth_cue = "low"
        notes = (
            "Side view shows a shallow profile relative to width. "
            "Low apparent depth cues. "
            "(Visual estimate — not a physical depth measurement.)"
        )

    return {
        "detected":           True,
        "confidence":         round(conf, 4),
        "depth_cue":          depth_cue,
        "measurement_status": "visual_estimate",
        "deformation_notes":  notes,
        "is_placeholder":     inference_result.get("is_placeholder", True),
        "error":              None,
    }


# ── Combined severity assessment ──────────────────────────────────────────────

# Numeric mapping for severity levels (for arithmetic below)
_SEVERITY_NUM = {"LOW": 1, "MEDIUM": 2, "HIGH": 3}
_DEPTH_NUM    = {"unavailable": 0, "low": 1, "moderate": 2, "high": 3}

# Severity from top-view area class
_AREA_TO_SEV = {
    "small":       "LOW",
    "medium":      "MEDIUM",
    "large":       "HIGH",
    "not_detected": None,
    "unknown":      None,
}

# Depth cue → severity contribution
_DEPTH_TO_SEV = {
    "low":         "LOW",
    "moderate":    "MEDIUM",
    "high":        "HIGH",
    "unavailable": None,
}


def calculate_combined_severity(
    top_view: dict,
    side_view: dict,
) -> tuple[str, str]:
    """
    Combine top-view area class and side-view depth cue into a severity.

    Returns
    -------
    (severity: str, quality: str)
      severity: LOW | MEDIUM | HIGH
      quality:  HIGH | MEDIUM | LOW | REVIEW REQUIRED
    """
    top_detected  = top_view.get("detected", False)
    side_detected = side_view.get("detected", False)

    area_class = top_view.get("area_class", "unknown")
    depth_cue  = side_view.get("depth_cue", "unavailable")

    top_sev  = _AREA_TO_SEV.get(area_class)
    side_sev = _DEPTH_TO_SEV.get(depth_cue)

    top_conf  = top_view.get("confidence", 0.0)
    side_conf = side_view.get("confidence", 0.0)
    weights   = _get_weights()
    min_conf  = weights["min_confidence"]

    # ── Case 1: Neither view detected a pothole ──────────────────────────────
    if not top_detected and not side_detected:
        return "LOW", "REVIEW REQUIRED"

    # ── Case 2: Only one view has a valid detection ──────────────────────────
    if top_detected and not side_detected:
        # Side view unavailable — use top view alone, lower quality
        quality = "MEDIUM" if top_conf >= min_conf else "LOW"
        return (top_sev or "LOW"), quality

    if side_detected and not top_detected:
        # Top view not available — use side view alone, lower quality
        quality = "MEDIUM" if side_conf >= min_conf else "LOW"
        return (_DEPTH_TO_SEV.get(depth_cue) or "LOW"), quality

    # ── Case 3: Both views detected — combine ────────────────────────────────
    both_conf_ok = top_conf >= min_conf and side_conf >= min_conf

    if top_sev is None:
        top_sev = "LOW"
    if side_sev is None:
        side_sev = "LOW"

    top_n  = _SEVERITY_NUM.get(top_sev, 1)
    side_n = _SEVERITY_NUM.get(side_sev, 1)

    # Check disagreement: differ by more than one severity level
    views_disagree = abs(top_n - side_n) >= 2

    if views_disagree:
        # Large disagreement — request review; use more conservative (lower) estimate
        combined_n = min(top_n, side_n)
        severity = {1: "LOW", 2: "MEDIUM", 3: "HIGH"}[combined_n]
        return severity, "REVIEW REQUIRED"

    # Weighted combination (top view gets slightly more weight for visible area)
    combined_n = round(top_n * 0.55 + side_n * 0.45)
    combined_n = max(1, min(3, combined_n))
    severity = {1: "LOW", 2: "MEDIUM", 3: "HIGH"}[combined_n]

    # Quality rating
    if both_conf_ok and not views_disagree:
        quality = "HIGH"
    elif both_conf_ok or (top_conf >= min_conf or side_conf >= min_conf):
        quality = "MEDIUM"
    else:
        quality = "LOW"

    return severity, quality


# ── Priority scoring ──────────────────────────────────────────────────────────

def calculate_priority_score(
    combined_severity: str,
    top_view: dict,
    side_view: dict,
    assessment_quality: str,
) -> tuple[float, str]:
    """
    Calculate a configurable 0–100 priority score.

    Formula (provisional — configurable via Settings):
      score = (severity_component  * severity_weight  * 100)
            + (area_component      * area_weight      * 100)
            + (depth_component     * depth_weight     * 100)
            + (reliability_factor  * reliability_weight * 100)

    Each component is normalised to [0, 1] before weighting.

    Returns
    -------
    (score: float, category: str)
    """
    w = _get_weights()

    # 1. Severity component (normalised 0–1)
    sev_n = _SEVERITY_NUM.get(combined_severity, 1)
    sev_component = (sev_n - 1) / 2.0  # LOW=0, MEDIUM=0.5, HIGH=1.0

    # 2. Area component from top view (normalised 0–1)
    area_ratio = top_view.get("measurements", {}).get("area_ratio", 0.0)
    # Clip area_ratio to [0, 0.30] range then normalise
    area_component = min(area_ratio / 0.30, 1.0)

    # 3. Depth cue component from side view (normalised 0–1)
    depth_cue = side_view.get("depth_cue", "unavailable")
    depth_n = _DEPTH_NUM.get(depth_cue, 0)
    depth_component = depth_n / 3.0  # 0=unavail, 1/3=low, 2/3=moderate, 1=high

    # 4. Reliability factor — uses average confidence, penalised by quality issues
    top_conf  = top_view.get("confidence", 0.0)
    side_conf = side_view.get("confidence", 0.0)
    top_det   = top_view.get("detected", False)
    side_det  = side_view.get("detected", False)

    if top_det and side_det:
        avg_conf = (top_conf + side_conf) / 2.0
    elif top_det:
        avg_conf = top_conf * 0.7   # penalise single-view
    elif side_det:
        avg_conf = side_conf * 0.7
    else:
        avg_conf = 0.0

    # Quality multiplier
    quality_mult = {"HIGH": 1.0, "MEDIUM": 0.8, "LOW": 0.6, "REVIEW REQUIRED": 0.5}.get(
        assessment_quality, 0.6
    )
    reliability = avg_conf * quality_mult

    # Compute weighted score (0–100)
    score = (
        sev_component  * w["severity_weight"]    * 100
        + area_component * w["area_weight"]      * 100
        + depth_component * w["depth_weight"]    * 100
        + reliability     * w["reliability_weight"] * 100
    )
    score = round(max(0.0, min(100.0, score)), 1)

    # Category thresholds
    if score <= w["low_max"]:
        category = "LOW PRIORITY"
    elif score <= w["medium_max"]:
        category = "MEDIUM PRIORITY"
    elif score <= w["high_max"]:
        category = "HIGH PRIORITY"
    else:
        category = "CRITICAL PRIORITY"

    return score, category


# ── Explanation builder ───────────────────────────────────────────────────────

def build_explanation(
    top_view: dict,
    side_view: dict,
    combined_severity: str,
    priority_score: float,
    priority_category: str,
    assessment_quality: str,
    views_disagree: bool = False,
) -> str:
    """Build a transparent, human-readable explanation of the assessment."""
    parts = []

    # Top view summary
    if top_view.get("detected"):
        ac  = top_view.get("area_class", "unknown")
        tc  = top_view.get("confidence", 0.0)
        area_ratio = top_view.get("measurements", {}).get("area_ratio", 0.0)
        parts.append(
            f"Top view: pothole detected (confidence {tc:.0%}), "
            f"visible area class = {ac} "
            f"(area ratio {area_ratio:.3f} — pixel-based estimate only)."
        )
    else:
        parts.append("Top view: pothole not detected or insufficient evidence.")

    # Side view summary
    if side_view.get("detected"):
        dc = side_view.get("depth_cue", "unavailable")
        sc = side_view.get("confidence", 0.0)
        parts.append(
            f"Side view: pothole detected (confidence {sc:.0%}), "
            f"apparent depth cue = {dc} "
            f"(visual estimate — not a physical measurement in centimetres)."
        )
    else:
        parts.append(
            "Side view: pothole not detected. Depth cue assessment unavailable."
        )

    # Combined
    parts.append(
        f"Combined severity: {combined_severity}. "
        f"Priority score: {priority_score:.0f}/100 ({priority_category})."
    )

    if views_disagree:
        parts.append(
            "NOTE: Top-view and side-view assessments differ significantly. "
            "Manual review is recommended."
        )

    if assessment_quality == "REVIEW REQUIRED":
        parts.append(
            "Assessment quality is insufficient for automatic classification. "
            "This report requires manual review by an administrator."
        )
    elif assessment_quality == "LOW":
        parts.append(
            "Detection confidence is low. Results should be treated as provisional."
        )

    # Disclaimer
    parts.append(
        "DISCLAIMER: This assessment is based on visual analysis of two photographs "
        "and is NOT a certified engineering measurement. "
        "Priority scores use provisional configurable weights."
    )

    return " ".join(parts)


# ── Main combined assessment entry point ──────────────────────────────────────

def assess_dual_view(
    top_inference: dict,
    side_inference: dict,
) -> dict:
    """
    Run the complete two-view assessment pipeline.

    Parameters
    ----------
    top_inference : dict
        Output of yolo_inference.run_inference_on_bytes() for the top view.
    side_inference : dict
        Output of yolo_inference.run_inference_on_bytes() for the side view.

    Returns
    -------
    dict matching the API response schema:
      top_view    : dict
      side_view   : dict
      combined_assessment : dict
    """
    # 1. Analyse each view independently
    top  = analyse_top_view(top_inference)
    side = analyse_side_view(side_inference)

    # 2. Combined severity
    combined_sev, quality = calculate_combined_severity(top, side)

    # 3. Check views_disagree flag
    top_sev_n  = _SEVERITY_NUM.get(_AREA_TO_SEV.get(top.get("area_class", "unknown"), "LOW") or "LOW", 1)
    side_sev_n = _SEVERITY_NUM.get(_DEPTH_TO_SEV.get(side.get("depth_cue", "unavailable"), "LOW") or "LOW", 1)
    views_disagree = abs(top_sev_n - side_sev_n) >= 2

    # 4. Priority score
    score, category = calculate_priority_score(combined_sev, top, side, quality)

    # 5. Manual review flag
    manual_review = quality == "REVIEW REQUIRED"

    # 6. Explanation
    explanation = build_explanation(
        top, side, combined_sev, score, category, quality, views_disagree
    )

    return {
        "top_view": {
            "detected":       top["detected"],
            "confidence":     top["confidence"],
            "measurements":   top["measurements"],
            "image_quality":  top["image_quality"],
            "area_class":     top["area_class"],
            "is_placeholder": top.get("is_placeholder", True),
        },
        "side_view": {
            "detected":           side["detected"],
            "confidence":         side["confidence"],
            "depth_cue":          side["depth_cue"],
            "measurement_status": side["measurement_status"],
            "deformation_notes":  side["deformation_notes"],
            "is_placeholder":     side.get("is_placeholder", True),
        },
        "combined_assessment": {
            "severity":              combined_sev,
            "priority_score":        score,
            "priority_category":     category,
            "assessment_quality":    quality,
            "manual_review_required": manual_review,
            "views_disagree":         views_disagree,
            "explanation":            explanation,
        },
    }
