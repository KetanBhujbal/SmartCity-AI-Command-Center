"""
Unit tests for pothole_detector package.

These tests do NOT require a pothole-trained model or GPU.
They use:
  - Data model tests: pure Python, zero dependencies
  - Severity/priority tests: pure Python, zero dependencies
  - Detector tests: use yolov8n.pt placeholder (downloaded on first run)
  - Visualise test: requires Pillow only

Run:
  cd ai
  pytest tests/test_detector.py -v

Markers:
  @pytest.mark.slow  — tests that load the YOLO model (skipped in fast mode)
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

# Make ai/ root importable
sys.path.insert(0, str(Path(__file__).parent.parent))

from pothole_detector.models import (
    BBoxNorm,
    BBoxPixels,
    Detection,
    DetectionResult,
    SeverityLevel,
    PriorityLevel,
)
from pothole_detector.severity import (
    calculate_area_ratio,
    calculate_severity,
    calculate_priority,
    SEVERITY_LOW_THRESHOLD,
    SEVERITY_MEDIUM_THRESHOLD,
    PRIORITY_LOW_THRESHOLD,
    PRIORITY_MEDIUM_THRESHOLD,
)


# ══════════════════════════════════════════════════════════════════════════════
# 1. Data model tests (no YOLO, no dependencies)
# ══════════════════════════════════════════════════════════════════════════════

class TestBBoxNorm:
    def test_cx_cy(self):
        bbox = BBoxNorm(x=0.1, y=0.2, w=0.4, h=0.6)
        assert abs(bbox.cx - 0.3) < 1e-9
        assert abs(bbox.cy - 0.5) < 1e-9

    def test_area(self):
        bbox = BBoxNorm(x=0.0, y=0.0, w=0.2, h=0.3)
        assert abs(bbox.area - 0.06) < 1e-9


class TestBBoxPixels:
    def test_dimensions(self):
        bbox = BBoxPixels(x1=100, y1=200, x2=300, y2=400)
        assert bbox.width  == 200
        assert bbox.height == 200


class TestDetection:
    def _make_detection(self, severity=SeverityLevel.medium, priority=PriorityLevel.medium):
        return Detection(
            class_name="pothole",
            confidence=0.82,
            bbox_norm=BBoxNorm(x=0.3, y=0.4, w=0.2, h=0.15),
            bbox_pixels=BBoxPixels(x1=192, y1=256, x2=320, y2=352),
            area_ratio=0.03,
            severity=severity,
            priority=priority,
        )

    def test_to_dict_keys(self):
        d = self._make_detection().to_dict()
        for key in ("class_name", "confidence", "bbox_norm", "bbox_pixels", "area_ratio", "severity", "priority"):
            assert key in d, f"Missing key: {key}"

    def test_confidence_rounded(self):
        det = self._make_detection()
        det.confidence = 0.123456789
        d = det.to_dict()
        assert d["confidence"] == round(0.123456789, 4)

    def test_severity_is_string_in_dict(self):
        d = self._make_detection(severity=SeverityLevel.high).to_dict()
        assert d["severity"] == "high"


class TestDetectionResult:
    def _empty_result(self):
        return DetectionResult(
            image_path="test.jpg",
            image_width=1280,
            image_height=720,
        )

    def test_has_pothole_false_when_empty(self):
        result = self._empty_result()
        assert result.has_pothole is False

    def test_best_detection_none_when_empty(self):
        result = self._empty_result()
        assert result.best_detection is None

    def test_to_dict_required_keys(self):
        result = self._empty_result()
        d = result.to_dict()
        for key in ("image", "image_width", "image_height", "has_pothole", "detections", "inference_time_ms", "model"):
            assert key in d, f"Missing key: {key}"

    def test_placeholder_warning_in_dict(self):
        result = self._empty_result()
        result.model_is_placeholder = True
        d = result.to_dict()
        assert "warning" in d

    def test_no_warning_when_real_model(self):
        result = self._empty_result()
        result.model_is_placeholder = False
        d = result.to_dict()
        assert "warning" not in d


# ══════════════════════════════════════════════════════════════════════════════
# 2. Severity / Priority calculation (pure Python, mirrors backend tests)
# ══════════════════════════════════════════════════════════════════════════════

class TestAreaRatio:
    def test_normalized_bbox(self):
        ratio = calculate_area_ratio(0.2, 0.3)
        assert abs(ratio - 0.06) < 0.001

    def test_tiny_bbox(self):
        ratio = calculate_area_ratio(0.01, 0.01)
        assert ratio < SEVERITY_LOW_THRESHOLD

    def test_large_bbox(self):
        ratio = calculate_area_ratio(0.5, 0.5)
        assert ratio >= SEVERITY_MEDIUM_THRESHOLD


class TestSeverity:
    def test_low(self):
        assert calculate_severity(0.03) == SeverityLevel.low

    def test_medium(self):
        assert calculate_severity(0.08) == SeverityLevel.medium

    def test_high(self):
        assert calculate_severity(0.20) == SeverityLevel.high

    def test_boundary_low_medium(self):
        # Exactly at low threshold → medium
        assert calculate_severity(SEVERITY_LOW_THRESHOLD) == SeverityLevel.medium

    def test_boundary_medium_high(self):
        # Exactly at medium threshold → high
        assert calculate_severity(SEVERITY_MEDIUM_THRESHOLD) == SeverityLevel.high

    def test_confidence_does_not_determine_severity(self):
        """
        Key invariant: confidence alone cannot affect severity.
        A tiny pothole detected with 99% confidence must still be LOW severity.
        """
        severity = calculate_severity(0.03)   # tiny pothole, ignores confidence
        assert severity == SeverityLevel.low, "Tiny pothole must be LOW regardless of confidence"


class TestPriority:
    def test_high_priority(self):
        # High severity + high confidence + large area
        # score = (3*0.5) + (0.95*0.3) + (25*0.2) = 1.5 + 0.285 + 5.0 = 6.785 → HIGH
        p = calculate_priority(SeverityLevel.high, 0.95, 0.25)
        assert p == PriorityLevel.high

    def test_low_priority(self):
        # Low severity + low confidence + tiny area
        # score = (1*0.5) + (0.5*0.3) + (2*0.2) = 0.5 + 0.15 + 0.4 = 1.05 → LOW
        p = calculate_priority(SeverityLevel.low, 0.5, 0.02)
        assert p == PriorityLevel.low

    def test_medium_priority(self):
        # Medium severity + moderate confidence
        # score = (2*0.5) + (0.7*0.3) + (6*0.2) = 1.0 + 0.21 + 1.2 = 2.41 → MEDIUM (< 2.5)
        p = calculate_priority(SeverityLevel.medium, 0.70, 0.06)
        assert p == PriorityLevel.medium

    def test_returns_priority_level_enum(self):
        p = calculate_priority(SeverityLevel.low, 0.5, 0.02)
        assert isinstance(p, PriorityLevel)


# ══════════════════════════════════════════════════════════════════════════════
# 3. Detector tests (require ultralytics / yolov8n.pt download)
# ══════════════════════════════════════════════════════════════════════════════

@pytest.mark.slow
class TestPotholeDetector:
    """Tests that load the YOLO placeholder model (downloads ~6 MB on first run)."""

    @pytest.fixture(scope="class")
    def detector(self):
        from pothole_detector import PotholeDetector
        # Use placeholder; no real model required
        return PotholeDetector(model_path=None, allow_placeholder=True)

    def test_instantiation(self, detector):
        assert detector is not None

    def test_is_placeholder(self, detector):
        assert detector.is_placeholder is True

    def test_model_path_set(self, detector):
        assert detector.model_path != ""

    def test_detect_returns_detection_result(self, detector, tmp_path):
        """Create a minimal synthetic test image and run detect."""
        from PIL import Image as PILImage
        img = PILImage.new("RGB", (640, 480), color=(100, 120, 80))
        img_path = tmp_path / "test_road.jpg"
        img.save(img_path)

        result = detector.detect(img_path)

        assert result.image_width == 640
        assert result.image_height == 480
        assert isinstance(result.detections, list)
        assert result.inference_time_ms >= 0
        assert result.model_is_placeholder is True

    def test_detect_dict_schema(self, detector, tmp_path):
        from PIL import Image as PILImage
        img = PILImage.new("RGB", (320, 240), color=(80, 90, 70))
        img_path = tmp_path / "small.jpg"
        img.save(img_path)

        result = detector.detect(img_path)
        d = result.to_dict()

        assert "image"            in d
        assert "has_pothole"      in d
        assert "detections"       in d
        assert "inference_time_ms" in d
        assert "warning"          in d  # placeholder warning always present

    def test_detect_from_pil_image(self, detector):
        from PIL import Image as PILImage
        img = PILImage.new("RGB", (640, 480), color=(60, 80, 60))
        result = detector.detect(img)
        assert result.image_path == "<PIL.Image>"

    def test_detect_from_numpy(self, detector):
        import numpy as np
        arr = np.zeros((480, 640, 3), dtype=np.uint8)
        result = detector.detect(arr)
        assert result.image_path == "<numpy.ndarray>"

    def test_model_not_found_raises(self):
        from pothole_detector import PotholeDetector, ModelNotFoundError
        with pytest.raises(ModelNotFoundError):
            PotholeDetector(
                model_path="nonexistent_model.pt",
                allow_placeholder=False,
            )

    def test_detect_batch(self, detector, tmp_path):
        from PIL import Image as PILImage
        images = []
        for i in range(3):
            img = PILImage.new("RGB", (320, 240), color=(i * 40, 60, 80))
            p = tmp_path / f"img_{i}.jpg"
            img.save(p)
            images.append(p)

        results = detector.detect_batch(images)
        assert len(results) == 3
        for r in results:
            assert r.image_width == 320


# ══════════════════════════════════════════════════════════════════════════════
# 4. Visualisation test
# ══════════════════════════════════════════════════════════════════════════════

class TestVisualize:
    def _make_result_with_detection(self) -> DetectionResult:
        det = Detection(
            class_name="pothole",
            confidence=0.85,
            bbox_norm=BBoxNorm(x=0.2, y=0.3, w=0.3, h=0.2),
            bbox_pixels=BBoxPixels(x1=64, y1=96, x2=160, y2=160),
            area_ratio=0.06,
            severity=SeverityLevel.medium,
            priority=PriorityLevel.medium,
        )
        return DetectionResult(
            image_path="fake.jpg",
            image_width=320,
            image_height=320,
            detections=[det],
            model_is_placeholder=True,
        )

    def test_draw_returns_pil_image(self):
        from PIL import Image as PILImage
        from pothole_detector.visualize import draw_detections

        img = PILImage.new("RGB", (320, 320), color=(100, 120, 80))
        result = self._make_result_with_detection()
        annotated = draw_detections(img, result)

        assert isinstance(annotated, PILImage.Image)

    def test_draw_same_size(self):
        from PIL import Image as PILImage
        from pothole_detector.visualize import draw_detections

        img = PILImage.new("RGB", (640, 480), color=(100, 120, 80))
        result = self._make_result_with_detection()
        annotated = draw_detections(img, result)

        assert annotated.size == (640, 480)

    def test_draw_empty_detections(self):
        """draw_detections should not crash on an empty detection list."""
        from PIL import Image as PILImage
        from pothole_detector.visualize import draw_detections

        img = PILImage.new("RGB", (320, 320), color=(80, 80, 80))
        result = DetectionResult(
            image_path="empty.jpg",
            image_width=320,
            image_height=320,
        )
        annotated = draw_detections(img, result)
        assert annotated is not None
