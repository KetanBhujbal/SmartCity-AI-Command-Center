"""
PotholeDetector — core inference class.

Usage
-----
from pothole_detector import PotholeDetector

detector = PotholeDetector(model_path="model/pothole_yolov8.pt")
result = detector.detect("path/to/road.jpg")

for det in result.detections:
    print(det.class_name, det.confidence, det.severity)

Notes
-----
* If model_path does not exist, ModelNotFoundError is raised with a clear
  message explaining where to place the model file.
* If no model_path is given (or fallback=True), the class downloads
  yolov8n.pt from Ultralytics (COCO-pretrained). This placeholder will NOT
  detect potholes specifically — it is only for smoke-testing the pipeline.
* All bbox values returned are in BOTH normalised [0,1] form AND pixel form.
* The class is thread-safe for inference (YOLO model state is read-only after load).
"""
from __future__ import annotations

import time
from pathlib import Path
from typing import Optional, Union

import numpy as np
from PIL import Image

from .models import (
    BBoxNorm,
    BBoxPixels,
    Detection,
    DetectionResult,
)
from .severity import calculate_area_ratio, calculate_severity, calculate_priority

# Default placeholder model (COCO-pretrained, downloads automatically)
_PLACEHOLDER_MODEL = "yolov8n.pt"

# Class name used for the pothole class in the real trained model
_POTHOLE_CLASS_NAME = "pothole"


class ModelNotFoundError(FileNotFoundError):
    """Raised when a specified model file does not exist."""


class PotholeDetector:
    """
    YOLOv8-based pothole detector.

    Parameters
    ----------
    model_path : str | Path | None
        Path to the `.pt` model file.
        - If None or the path does not exist AND allow_placeholder=True,
          falls back to `yolov8n.pt` (COCO-pretrained placeholder).
        - If the path does not exist AND allow_placeholder=False,
          raises ModelNotFoundError.
    conf_threshold : float
        Minimum confidence to include a detection (default 0.25).
    device : str
        Inference device: 'cpu', 'cuda', 'mps', or '' (auto-detect).
    allow_placeholder : bool
        Whether to silently fall back to the COCO placeholder when the
        specified model is missing (default True). Set to False in production.
    """

    def __init__(
        self,
        model_path: Optional[Union[str, Path]] = None,
        conf_threshold: float = 0.25,
        device: str = "",
        allow_placeholder: bool = True,
    ):
        from ultralytics import YOLO  # lazy import so module loads without torch

        self.conf_threshold = conf_threshold
        self.device = device
        self._is_placeholder = False

        # Resolve model path
        resolved = self._resolve_model(model_path, allow_placeholder)
        self._model_path = str(resolved)

        # Load YOLO model. TFLite exports do not embed the task, so set it.
        load_kwargs = {}
        if self._model_path.lower().endswith(".tflite"):
            load_kwargs["task"] = "detect"
        self._model = YOLO(self._model_path, **load_kwargs)
        if device:
            self._model.to(device)

    # ── Public API ─────────────────────────────────────────────────────────────

    def detect(
        self,
        source: Union[str, Path, "Image.Image", np.ndarray],
    ) -> DetectionResult:
        """
        Run pothole detection on a single image.

        Parameters
        ----------
        source : file path (str/Path), PIL Image, or numpy array (H, W, C BGR)

        Returns
        -------
        DetectionResult with all detections, bboxes, severity, priority.
        """
        # Determine image dimensions before inference
        img_w, img_h, source_label = self._load_image_meta(source)

        t0 = time.perf_counter()
        results = self._model.predict(
            source=source,
            conf=self.conf_threshold,
            device=self.device if self.device else None,
            verbose=False,
        )
        elapsed_ms = (time.perf_counter() - t0) * 1000.0

        detections: list[Detection] = []
        for r in results:
            for box in r.boxes:
                det = self._parse_box(box, img_w, img_h)
                if det is not None:
                    detections.append(det)

        return DetectionResult(
            image_path=source_label,
            image_width=img_w,
            image_height=img_h,
            detections=detections,
            inference_time_ms=round(elapsed_ms, 2),
            model_path=self._model_path,
            model_is_placeholder=self._is_placeholder,
        )

    def detect_batch(
        self,
        sources: list[Union[str, Path, "Image.Image", np.ndarray]],
    ) -> list[DetectionResult]:
        """Run detection on a list of images. Returns a list of DetectionResult."""
        return [self.detect(src) for src in sources]

    @property
    def model_path(self) -> str:
        return self._model_path

    @property
    def is_placeholder(self) -> bool:
        """True if using the COCO placeholder model instead of a real pothole model."""
        return self._is_placeholder

    # ── Private helpers ────────────────────────────────────────────────────────

    def _resolve_model(
        self,
        model_path: Optional[Union[str, Path]],
        allow_placeholder: bool,
    ) -> Path:
        """Resolve model path, falling back to placeholder if needed."""
        if model_path is None:
            self._is_placeholder = True
            return Path(_PLACEHOLDER_MODEL)

        p = Path(model_path)
        if p.exists():
            return p

        # Model file not found
        if allow_placeholder:
            self._is_placeholder = True
            return Path(_PLACEHOLDER_MODEL)
        else:
            raise ModelNotFoundError(
                f"Model file not found: {p.resolve()}\n\n"
                "To fix this:\n"
                "  1. Train a pothole model:  python train.py\n"
                "  2. Or download a pre-trained model and place it at:\n"
                f"     {p.resolve()}\n\n"
                "The model file must be a YOLOv8 .pt weights file."
            )

    @staticmethod
    def _load_image_meta(
        source: Union[str, Path, "Image.Image", np.ndarray],
    ) -> tuple[int, int, str]:
        """Return (width, height, label) without loading the full image if possible."""
        if isinstance(source, (str, Path)):
            img = Image.open(source)
            w, h = img.size
            label = str(source)
        elif isinstance(source, Image.Image):
            w, h = source.size
            label = "<PIL.Image>"
        elif isinstance(source, np.ndarray):
            h, w = source.shape[:2]
            label = "<numpy.ndarray>"
        else:
            raise TypeError(f"Unsupported source type: {type(source)}")
        return w, h, label

    def _parse_box(self, box, img_w: int, img_h: int) -> Optional[Detection]:
        """Parse a single YOLO box result into a Detection dataclass."""
        try:
            # Confidence
            conf = float(box.conf[0])

            # Class name
            cls_id = int(box.cls[0])
            cls_name = self._model.names.get(cls_id, f"class_{cls_id}")

            # Pixel bbox (xyxy format)
            x1, y1, x2, y2 = [int(v) for v in box.xyxy[0].tolist()]

            # Normalised bbox (top-left x,y + w,h)
            nx = x1 / img_w
            ny = y1 / img_h
            nw = (x2 - x1) / img_w
            nh = (y2 - y1) / img_h

            area_ratio = calculate_area_ratio(nw, nh)
            severity = calculate_severity(area_ratio)
            priority = calculate_priority(severity, conf, area_ratio)

            return Detection(
                class_name=cls_name,
                confidence=conf,
                bbox_norm=BBoxNorm(x=nx, y=ny, w=nw, h=nh),
                bbox_pixels=BBoxPixels(x1=x1, y1=y1, x2=x2, y2=y2),
                area_ratio=area_ratio,
                severity=severity,
                priority=priority,
            )
        except Exception:
            return None
