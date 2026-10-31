"""
pothole_detector — public package interface.

Quick usage:
    from pothole_detector import PotholeDetector, DetectionResult, Detection
    from pothole_detector.visualize import draw_detections
    from pothole_detector.severity import calculate_severity, calculate_priority
"""
from .detector import PotholeDetector, ModelNotFoundError
from .models import (
    Detection,
    DetectionResult,
    BBoxNorm,
    BBoxPixels,
    SeverityLevel,
    PriorityLevel,
)

__all__ = [
    "PotholeDetector",
    "ModelNotFoundError",
    "Detection",
    "DetectionResult",
    "BBoxNorm",
    "BBoxPixels",
    "SeverityLevel",
    "PriorityLevel",
]
