"""
waste_inference.py — Server-side Keras (.h5) waste classification service.

Loads the MobileNetV2 waste classification model from ai/model/waste_model.h5
once on startup (or lazily on first use if startup preloading was skipped) and
runs 4-class prediction independently of YOLOv8 pothole detection.

Exact class order verified against EcoConnect train.py (flow_from_directory on
dataset/train) and waste_model.h5:
    ['Hazardous', 'Non-Recyclable', 'Organic', 'Recyclable']
"""
from __future__ import annotations

import io
import logging
import os
import threading
import time
from pathlib import Path
from typing import Any, Optional

import numpy as np
from PIL import Image as PILImage, UnidentifiedImageError

from app.config import get_settings

log = logging.getLogger(__name__)

# Exact alphabetical class order matching ImageDataGenerator.flow_from_directory
WASTE_CLASSES: tuple[str, ...] = (
    "Hazardous",
    "Non-Recyclable",
    "Organic",
    "Recyclable",
)
INPUT_SIZE: tuple[int, int] = (224, 224)
MODEL_VERSION: str = "waste_mobilenetv2_h5"

_THIS_DIR = Path(__file__).resolve().parent       # backend/app/services/
_BACKEND_DIR = _THIS_DIR.parents[1]               # backend/
_PROJECT_ROOT = _BACKEND_DIR.parent               # project root
_DEFAULT_MODEL_PATH = _PROJECT_ROOT / "ai" / "model" / "waste_model.h5"

_model = None
_model_path: Optional[str] = None
_load_error: Optional[str] = None
_load_lock = threading.Lock()


class InvalidWasteImageError(ValueError):
    """Raised when uploaded bytes cannot be decoded as a valid image."""


def resolve_waste_model_path() -> Path:
    """Resolve the path to waste_model.h5 using config override or default ai/model path."""
    settings = get_settings()
    override = (getattr(settings, "waste_model_path", "") or os.getenv("WASTE_MODEL_PATH", "")).strip()
    if override:
        p = Path(override)
        return p if p.is_absolute() else (_BACKEND_DIR / p).resolve()
    return _DEFAULT_MODEL_PATH


def load_waste_model(force_reload: bool = False) -> bool:
    """
    Load waste_model.h5 once with graceful error handling.
    Returns True if the model is ready, False otherwise.
    """
    global _model, _model_path, _load_error

    with _load_lock:
        if _model is not None and not force_reload:
            return True

        target = resolve_waste_model_path()
        _model_path = str(target)
        if not target.is_file():
            _load_error = f"Waste model file not found at {target}"
            log.error(_load_error)
            _model = None
            return False

        try:
            os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")
            import tensorflow as tf

            loaded = tf.keras.models.load_model(str(target), compile=False)
            output_shape = getattr(loaded, "output_shape", None)
            if not output_shape or output_shape[-1] != len(WASTE_CLASSES):
                raise ValueError(
                    f"Unexpected model output shape {output_shape}; expected (*, {len(WASTE_CLASSES)})"
                )
            _model = loaded
            _load_error = None
            log.info(
                "Waste classifier loaded: %s (input=%s, output=%s)",
                _model_path,
                getattr(loaded, "input_shape", None),
                output_shape,
            )
            return True
        except Exception as exc:
            _model = None
            _load_error = f"Failed to load waste model: {exc}"
            log.error(_load_error)
            return False


def get_waste_model_info() -> dict[str, Any]:
    """Return non-sensitive metadata about the waste classifier state."""
    return {
        "loaded": _model is not None,
        "model_path": _model_path or str(resolve_waste_model_path()),
        "model_version": MODEL_VERSION,
        "classes": list(WASTE_CLASSES),
        "input_size": list(INPUT_SIZE),
        "error": _load_error,
    }


def preprocess_waste_image(image_bytes: bytes) -> tuple[np.ndarray, int, int]:
    """
    Validate raw bytes and preprocess an image for MobileNetV2 inference:
      1. Verify image readability via Pillow
      2. Convert RGB/grayscale/RGBA/palette cleanly to RGB
      3. Resize to 224x224
      4. Scale pixels to [0, 1] (/ 255.0) and add batch dimension
    """
    if not image_bytes:
        raise InvalidWasteImageError("Empty image file.")

    try:
        with PILImage.open(io.BytesIO(image_bytes)) as verify_img:
            verify_img.verify()
        with PILImage.open(io.BytesIO(image_bytes)) as img:
            orig_w, orig_h = img.size
            rgb = img.convert("RGB")
            resized = rgb.resize(INPUT_SIZE)
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise InvalidWasteImageError(f"Invalid or corrupted image file: {exc}") from exc

    arr = np.asarray(resized, dtype=np.float32) / 255.0
    batch = np.expand_dims(arr, axis=0)
    return batch, orig_w, orig_h


def predict_waste(image_bytes: bytes) -> dict[str, Any]:
    """
    Run 4-class waste classification on raw image bytes.

    Raises
    ------
    InvalidWasteImageError
        If image bytes are empty or cannot be decoded.
    RuntimeError
        If the Keras model could not be loaded.
    """
    batch, orig_w, orig_h = preprocess_waste_image(image_bytes)

    if _model is None and not load_waste_model():
        raise RuntimeError(_load_error or "Waste classification model is unavailable.")

    settings = get_settings()
    threshold = float(getattr(settings, "waste_confidence_threshold", 0.60))

    start = time.perf_counter()
    raw_preds = _model.predict(batch, verbose=0)[0]
    elapsed_ms = round((time.perf_counter() - start) * 1000.0, 2)

    probs_vec = [float(p) for p in raw_preds]
    top_idx = int(np.argmax(raw_preds))
    predicted_class = WASTE_CLASSES[top_idx]
    confidence = round(probs_vec[top_idx], 6)
    probabilities = {
        label: round(probs_vec[idx], 6)
        for idx, label in enumerate(WASTE_CLASSES)
    }

    return {
        "predicted_class": predicted_class,
        "confidence": confidence,
        "probabilities": probabilities,
        "low_confidence": confidence < threshold,
        "confidence_threshold": threshold,
        "model_version": MODEL_VERSION,
        "inference_time_ms": elapsed_ms,
        "image_width": orig_w,
        "image_height": orig_h,
    }
