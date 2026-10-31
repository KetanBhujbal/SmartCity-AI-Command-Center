"""
Severity and Priority calculation service.

NOTE: AI confidence ≠ pothole severity.
  - confidence: how certain the model is that it detected a pothole (AI output)
  - severity:   how bad the pothole is (rule-based on physical size)
  - priority:   operational urgency (combines severity + confidence + size)

All thresholds are read from settings so they can be tuned via environment
variables without code changes.
"""
from app.config import get_settings
from app.models.pothole_report import SeverityLevel, PriorityLevel

settings = get_settings()


# ── Severity ─────────────────────────────────────────────────────────────────

def calculate_area_ratio(
    bbox_width: float,
    bbox_height: float,
    image_width: int,
    image_height: int,
) -> float:
    """
    Pothole area ratio = (bbox_w * bbox_h) / (img_w * img_h).
    Both bbox dimensions must be in the same unit (normalised 0-1 OR pixels).

    We accept normalised values (0-1) from the Android / AI module.
    Ratio is therefore: bbox_w_norm * bbox_h_norm (already divided by image dims).
    """
    ratio = bbox_width * bbox_height  # already normalised
    return round(float(ratio), 6)


def calculate_severity(area_ratio: float) -> SeverityLevel:
    """
    Rule-based severity from bounding-box area ratio.

    Thresholds (configurable via env):
      ratio < LOW_THRESHOLD   → low
      ratio < MED_THRESHOLD   → medium
      ratio >= MED_THRESHOLD  → high

    Default values: 0.05 (5%) and 0.15 (15%) of image area.
    """
    if area_ratio < settings.severity_low_threshold:
        return SeverityLevel.low
    elif area_ratio < settings.severity_medium_threshold:
        return SeverityLevel.medium
    else:
        return SeverityLevel.high


# ── Priority ─────────────────────────────────────────────────────────────────

_SEVERITY_NUMERIC: dict[SeverityLevel, float] = {
    SeverityLevel.low: 1.0,
    SeverityLevel.medium: 2.0,
    SeverityLevel.high: 3.0,
}


def calculate_priority(
    severity: SeverityLevel,
    confidence: float,
    area_ratio: float,
) -> PriorityLevel:
    """
    Priority score formula (all weights configurable via env):

      score = (severity_numeric  * SEVERITY_WEIGHT)
            + (confidence        * CONFIDENCE_WEIGHT)
            + (area_ratio * 100  * AREA_WEIGHT)

    Mapping:
      score < LOW_THRESHOLD   → low
      score < MED_THRESHOLD   → medium
      score >= MED_THRESHOLD  → high

    The area_ratio is multiplied by 100 to bring it into a comparable range
    with severity (1-3) and confidence (0-1 → conceptually 0-100 if *100, but
    we keep weight low so it doesn't dominate).
    """
    sev_val = _SEVERITY_NUMERIC[severity]
    score = (
        sev_val * settings.priority_severity_weight
        + confidence * settings.priority_confidence_weight
        + (area_ratio * 100) * settings.priority_area_weight
    )

    if score < settings.priority_low_threshold:
        return PriorityLevel.low
    elif score < settings.priority_medium_threshold:
        return PriorityLevel.medium
    else:
        return PriorityLevel.high
