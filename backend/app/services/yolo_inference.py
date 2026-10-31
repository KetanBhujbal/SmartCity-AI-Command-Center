"""
yolo_inference.py — Server-side YOLO inference wrapper for the FastAPI backend.

Loads the PotholeDetector from the ai/ module and exposes a simple function
that accepts raw image bytes and returns a structured dict.

The backend AI directory is expected to be at ../../ai relative to this file,
or the path can be overridden via the YOLO_MODEL_PATH environment variable.

IMPORTANT NOTES:
  - Detection confidence ≠ pothole severity.
  - Bounding-box measurements are in pixels (not real-world metres).
  - The model may or may not be a true pothole-trained model; if the fallback
    placeholder (yolov8n.pt / COCO) is loaded, this is flagged in the result.
"""
from __future__ import annotations

import io
import logging
import os
import sys
from pathlib import Path
from typing import Optional

log = logging.getLogger(__name__)

# ── Path resolution ────────────────────────────────────────────────────────────
# The ai/ directory sits alongside backend/ in the project root.
_THIS_DIR = Path(__file__).resolve().parent          # backend/app/services/
_BACKEND_DIR = _THIS_DIR.parents[1]                  # backend/
_PROJECT_ROOT = _BACKEND_DIR.parent                  # project root
_AI_DIR = _PROJECT_ROOT / "ai"

# Allow importing pothole_detector if ai/ is on the path
if str(_AI_DIR) not in sys.path:
    sys.path.insert(0, str(_AI_DIR))

# Allow YOLO_MODEL_PATH env override.
# Prefer a pothole-trained model. The .pt file is optional; the trained
# YOLOv8n TFLite weights shipped with the Android app (class "Potholes")
# are used when the .pt file is not present. yolov8n.pt is COCO-only and
# cannot detect potholes — it is a last-resort placeholder.
_DEFAULT_MODEL = _AI_DIR / "model" / "pothole_yolov8.pt"
_TFLITE_CANDIDATES = (
    _AI_DIR / "model" / "pothole_yolov8.tflite",
    _PROJECT_ROOT / "android" / "app" / "src" / "main" / "assets" / "pothole_yolov8.tflite",
)
_FALLBACK_YOLO = _PROJECT_ROOT / "yolov8n.pt"


# ── Lazy singleton detector ────────────────────────────────────────────────────

_detector = None
_detector_model_path: Optional[str] = None


def _get_detector():
    """Load (or reuse) the PotholeDetector singleton."""
    global _detector, _detector_model_path

    if _detector is not None:
        return _detector

    try:
        from pothole_detector import PotholeDetector
    except ImportError:
        log.error(
            "Could not import pothole_detector — is the ai/ directory accessible? "
            "Expected path: %s", _AI_DIR
        )
        return None

    model_path, allow_placeholder = _resolve_model_path()

    try:
        _detector = PotholeDetector(
            model_path=str(model_path) if model_path else None,
            conf_threshold=0.25,
            allow_placeholder=allow_placeholder,
        )
        _detector_model_path = _detector.model_path
        log.info(
            "YOLO detector loaded: %s (placeholder=%s)",
            _detector_model_path, _detector.is_placeholder,
        )
    except Exception as exc:
        log.error("Failed to load PotholeDetector: %s", exc)
        _detector = None

    return _detector


# ── Public API ─────────────────────────────────────────────────────────────────


def run_inference_on_bytes(image_bytes: bytes, view_label: str = "image") -> dict:
    """
    Run YOLO pothole detection on raw image bytes.

    Parameters
    ----------
    image_bytes : bytes
        Raw JPEG/PNG/WebP image data.
    view_label : str
        Label used in log messages (e.g. 'top_view', 'side_view').

    Returns
    -------
    dict with keys:
        detected          bool
        confidence        float  (0.0 if not detected)
        bbox_width_px     int    (pixels)
        bbox_height_px    int    (pixels)
        bbox_x_norm       float  (normalised 0–1)
        bbox_y_norm       float  (normalised 0–1)
        bbox_w_norm       float  (normalised 0–1)
        bbox_h_norm       float  (normalised 0–1)
        area_ratio        float  (bbox_w_norm * bbox_h_norm)
        image_width       int
        image_height      int
        is_placeholder    bool   (True if COCO fallback model used)
        inference_time_ms float
        error             str | None  (set on failure)
    """
    empty = {
        "detected": False,
        "confidence": 0.0,
        "bbox_width_px": 0,
        "bbox_height_px": 0,
        "bbox_x_norm": 0.0,
        "bbox_y_norm": 0.0,
        "bbox_w_norm": 0.0,
        "bbox_h_norm": 0.0,
        "area_ratio": 0.0,
        "image_width": 0,
        "image_height": 0,
        "is_placeholder": True,
        "inference_time_ms": 0.0,
        "error": None,
    }

    detector = _get_detector()
    if detector is None:
        log.error("YOLO detector unavailable for %s", view_label)
        return {**empty, "error": "YOLO model unavailable"}

    try:
        from PIL import Image as PILImage
        pil_img = PILImage.open(io.BytesIO(image_bytes)).convert("RGB")

        result = detector.detect(pil_img)
        detections = _pothole_detections(detector, result)

        if not detections:
            log.info("%s: no pothole detected (img=%dx%d, time=%.1fms)",
                     view_label, result.image_width, result.image_height,
                     result.inference_time_ms)
            return {
                **empty,
                "image_width":       result.image_width,
                "image_height":      result.image_height,
                "is_placeholder":    result.model_is_placeholder,
                "inference_time_ms": result.inference_time_ms,
            }

        # Pick the highest-confidence pothole
        best = max(detections, key=lambda d: d.confidence)
        w_px = best.bbox_pixels.x2 - best.bbox_pixels.x1
        h_px = best.bbox_pixels.y2 - best.bbox_pixels.y1

        log.info(
            "%s: detected conf=%.2f bbox=%dx%d area_ratio=%.4f",
            view_label, best.confidence, w_px, h_px, best.area_ratio,
        )
        return {
            "detected":        True,
            "confidence":      round(best.confidence, 4),
            "bbox_width_px":   w_px,
            "bbox_height_px":  h_px,
            "bbox_x_norm":     round(best.bbox_norm.x, 6),
            "bbox_y_norm":     round(best.bbox_norm.y, 6),
            "bbox_w_norm":     round(best.bbox_norm.w, 6),
            "bbox_h_norm":     round(best.bbox_norm.h, 6),
            "area_ratio":      round(best.area_ratio, 6),
            "image_width":     result.image_width,
            "image_height":    result.image_height,
            "is_placeholder":  result.model_is_placeholder,
            "inference_time_ms": result.inference_time_ms,
            "error":           None,
        }

    except Exception as exc:
        log.exception("YOLO inference failed on %s: %s", view_label, exc)
        return {**empty, "error": f"Inference error: {exc}"}


def _resolve_model_path() -> tuple[Optional[Path], bool]:
    """
    Return (path, allow_placeholder).

    allow_placeholder is True only when no pothole-trained weights exist,
    so a missing .pt file does not silently replace the TFLite pothole model
    with COCO yolov8n.
    """
    env_path = os.environ.get("YOLO_MODEL_PATH")
    if env_path and Path(env_path).exists():
        return Path(env_path), False
    if _DEFAULT_MODEL.exists():
        return _DEFAULT_MODEL, False
    for candidate in _TFLITE_CANDIDATES:
        if candidate.exists():
            log.info("Using trained pothole TFLite model: %s", candidate)
            return candidate, False
    if _FALLBACK_YOLO.exists():
        log.warning(
            "Pothole model not found (.pt or .tflite). Using COCO placeholder %s — "
            "potholes will not be detected.",
            _FALLBACK_YOLO,
        )
        return _FALLBACK_YOLO, True
    return None, True


def _pothole_detections(detector, result) -> list:
    """
    Keep only pothole-class boxes.

    The trained model labels its class "Potholes". The COCO placeholder
    labels cars, people, and so on — those must not be scored as potholes.
    """
    names = {}
    try:
        names = getattr(detector._model, "names", {}) or {}
    except Exception:
        names = {}

    def is_pothole(name: str) -> bool:
        return "pothole" in str(name or "").lower()

    model_has_pothole_class = any(is_pothole(v) for v in names.values())
    if model_has_pothole_class:
        return [d for d in result.detections if is_pothole(d.class_name)]
    if result.model_is_placeholder:
        return []
    return list(result.detections)


def get_model_info() -> dict:
    """Return current model metadata for API responses."""
    detector = _get_detector()
    if detector is None:
        return {"available": False, "model_path": None, "is_placeholder": True}
    return {
        "available":      True,
        "model_path":     detector.model_path,
        "is_placeholder": detector.is_placeholder,
    }
