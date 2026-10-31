# Pothole Detection — Data Classes

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


class SeverityLevel(str, Enum):
    low = "low"
    medium = "medium"
    high = "high"


class PriorityLevel(str, Enum):
    low = "low"
    medium = "medium"
    high = "high"


@dataclass
class BBoxNorm:
    """Normalised bounding box (values in [0, 1])."""
    x: float   # left edge  (cx - w/2 in YOLO → converted to top-left x)
    y: float   # top edge
    w: float   # width
    h: float   # height

    @property
    def cx(self) -> float:
        return self.x + self.w / 2

    @property
    def cy(self) -> float:
        return self.y + self.h / 2

    @property
    def area(self) -> float:
        return self.w * self.h


@dataclass
class BBoxPixels:
    """Absolute pixel bounding box."""
    x1: int
    y1: int
    x2: int
    y2: int

    @property
    def width(self) -> int:
        return self.x2 - self.x1

    @property
    def height(self) -> int:
        return self.y2 - self.y1


@dataclass
class Detection:
    """Single pothole detection from YOLO inference."""
    class_name: str
    confidence: float
    bbox_norm: BBoxNorm
    bbox_pixels: BBoxPixels
    area_ratio: float
    severity: SeverityLevel
    priority: PriorityLevel

    def to_dict(self) -> dict:
        return {
            "class_name": self.class_name,
            "confidence": round(self.confidence, 4),
            "bbox_norm": {
                "x": round(self.bbox_norm.x, 6),
                "y": round(self.bbox_norm.y, 6),
                "w": round(self.bbox_norm.w, 6),
                "h": round(self.bbox_norm.h, 6),
            },
            "bbox_pixels": {
                "x1": self.bbox_pixels.x1,
                "y1": self.bbox_pixels.y1,
                "x2": self.bbox_pixels.x2,
                "y2": self.bbox_pixels.y2,
            },
            "area_ratio": round(self.area_ratio, 6),
            "severity": self.severity.value,
            "priority": self.priority.value,
        }


@dataclass
class DetectionResult:
    """
    Full inference result for one image.

    Fields
    ------
    image_path      : source image path (or '<array>' for numpy/PIL input)
    image_width     : source image width in pixels
    image_height    : source image height in pixels
    detections      : list of individual Detection objects (may be empty)
    inference_time_ms : wall-clock inference time in milliseconds
    model_path      : path to the model file that produced these results
    model_is_placeholder : True when using the COCO fallback model, not a real pothole model
    """
    image_path: str
    image_width: int
    image_height: int
    detections: list[Detection] = field(default_factory=list)
    inference_time_ms: float = 0.0
    model_path: str = ""
    model_is_placeholder: bool = False

    @property
    def has_pothole(self) -> bool:
        return len(self.detections) > 0

    @property
    def best_detection(self) -> Optional[Detection]:
        """Returns the highest-confidence detection, or None."""
        if not self.detections:
            return None
        return max(self.detections, key=lambda d: d.confidence)

    def to_dict(self) -> dict:
        d = {
            "image": self.image_path,
            "image_width": self.image_width,
            "image_height": self.image_height,
            "has_pothole": self.has_pothole,
            "detections": [det.to_dict() for det in self.detections],
            "inference_time_ms": round(self.inference_time_ms, 2),
            "model": self.model_path,
        }
        if self.model_is_placeholder:
            d["warning"] = (
                "Using COCO placeholder model — not a pothole-specific model. "
                "Place a trained pothole_yolov8.pt in ai/model/ for real detection."
            )
        return d
