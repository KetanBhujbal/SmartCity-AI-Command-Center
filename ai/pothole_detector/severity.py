"""
Severity and Priority calculation — standalone AI module version.

Mirrors the backend's app/services/severity_service.py logic exactly so that
the AI module can produce the same labels as the backend without importing it.

Thresholds (matching backend defaults):
  area_ratio < 0.05  → low severity
  area_ratio < 0.15  → medium severity
  area_ratio ≥ 0.15  → high severity

Priority score formula:
  score = (severity_numeric * 0.5) + (confidence * 0.3) + (area_ratio * 100 * 0.2)
  score < 1.5  → low
  score < 2.5  → medium
  score ≥ 2.5  → high

NOTE: AI confidence ≠ severity. Confidence = how certain the model saw a pothole.
      Severity = how physically large/bad the pothole is (area ratio).
"""
from .models import SeverityLevel, PriorityLevel

# ── Thresholds (tune here or expose via config) ────────────────────────────────
SEVERITY_LOW_THRESHOLD: float = 0.05    # < 5% of image area → low
SEVERITY_MEDIUM_THRESHOLD: float = 0.15  # 5–15% → medium, ≥ 15% → high

PRIORITY_SEVERITY_WEIGHT: float = 0.5
PRIORITY_CONFIDENCE_WEIGHT: float = 0.3
PRIORITY_AREA_WEIGHT: float = 0.2
PRIORITY_LOW_THRESHOLD: float = 1.5
PRIORITY_MEDIUM_THRESHOLD: float = 2.5

_SEVERITY_NUMERIC: dict[SeverityLevel, float] = {
    SeverityLevel.low: 1.0,
    SeverityLevel.medium: 2.0,
    SeverityLevel.high: 3.0,
}


# ── Severity ───────────────────────────────────────────────────────────────────

def calculate_area_ratio(bbox_width_norm: float, bbox_height_norm: float) -> float:
    """
    Pothole area ratio from normalised bounding box dimensions.

    Parameters
    ----------
    bbox_width_norm  : normalised bbox width  (0-1)
    bbox_height_norm : normalised bbox height (0-1)

    Returns
    -------
    area_ratio : float in [0, 1] — fraction of image area covered by bbox
    """
    ratio = bbox_width_norm * bbox_height_norm
    return round(float(ratio), 6)


def calculate_severity(area_ratio: float) -> SeverityLevel:
    """
    Rule-based severity classification from bounding-box area ratio.

    Parameters
    ----------
    area_ratio : fraction of image covered by the pothole bbox (0-1)

    Returns
    -------
    SeverityLevel : low | medium | high
    """
    if area_ratio < SEVERITY_LOW_THRESHOLD:
        return SeverityLevel.low
    elif area_ratio < SEVERITY_MEDIUM_THRESHOLD:
        return SeverityLevel.medium
    else:
        return SeverityLevel.high


# ── Priority ───────────────────────────────────────────────────────────────────

def calculate_priority(
    severity: SeverityLevel,
    confidence: float,
    area_ratio: float,
) -> PriorityLevel:
    """
    Priority score combining severity, detection confidence, and physical size.

    Parameters
    ----------
    severity   : SeverityLevel (low/medium/high)
    confidence : YOLO confidence score (0.0–1.0)
    area_ratio : fraction of image area covered by bbox

    Returns
    -------
    PriorityLevel : low | medium | high
    """
    sev_val = _SEVERITY_NUMERIC[severity]
    score = (
        sev_val      * PRIORITY_SEVERITY_WEIGHT
        + confidence * PRIORITY_CONFIDENCE_WEIGHT
        + (area_ratio * 100) * PRIORITY_AREA_WEIGHT
    )

    if score < PRIORITY_LOW_THRESHOLD:
        return PriorityLevel.low
    elif score < PRIORITY_MEDIUM_THRESHOLD:
        return PriorityLevel.medium
    else:
        return PriorityLevel.high
