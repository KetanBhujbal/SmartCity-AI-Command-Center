# AI Pothole Detection Module

Standalone Python package for **YOLOv8-based pothole detection** with severity and priority classification.

> ⚠️ **Important:** The system will not claim accurate pothole detection until a real pothole-trained model (`model/pothole_yolov8.pt`) is supplied. Until then, a COCO-pretrained placeholder is used for smoke-testing only.

---

## Structure

```
ai/
├── pothole_detector/         ← Core Python package
│   ├── __init__.py           ← Public API
│   ├── detector.py           ← PotholeDetector class (YOLOv8 inference)
│   ├── models.py             ← Data classes (Detection, DetectionResult, ...)
│   ├── severity.py           ← Severity & Priority calculation
│   └── visualize.py          ← draw_detections() — annotated image helper
│
├── dataset/                  ← Dataset directory (populate with images)
│   ├── data.yaml             ← YOLOv8 dataset config
│   ├── README.md             ← Dataset setup guide
│   ├── images/train/         ← (you populate this)
│   ├── images/val/
│   └── labels/train/ ...
│
├── model/                    ← Model weights directory
│   └── README.md             ← Where to place pothole_yolov8.pt
│
├── tests/
│   └── test_detector.py      ← pytest test suite
│
├── detect.py                 ← CLI: run inference on images
├── train.py                  ← CLI: fine-tune YOLOv8
├── validate.py               ← CLI: evaluate model metrics
├── requirements.txt
└── pytest.ini
```

---

## Quick Start

### 1. Install dependencies

```bash
cd ai
pip install -r requirements.txt
```

### 2. Run inference (placeholder mode — no real model needed)

```bash
python detect.py --source path/to/road.jpg
```

Output:
```json
{
  "image": "road.jpg",
  "image_width": 1280,
  "image_height": 720,
  "has_pothole": false,
  "detections": [],
  "inference_time_ms": 41.2,
  "model": "yolov8n.pt",
  "warning": "Using COCO placeholder model — not a pothole-specific model. ..."
}
```

### 3. Run tests

```bash
# Fast tests only (no model download required)
pytest tests/ -v -m "not slow"

# All tests including detector (downloads ~6 MB yolov8n.pt on first run)
pytest tests/ -v
```

---

## Severity & Priority Logic

### Severity (from bounding box area ratio)

```
area_ratio = bbox_width_norm × bbox_height_norm

area_ratio < 0.05  → LOW    (small pothole)
area_ratio < 0.15  → MEDIUM
area_ratio ≥ 0.15  → HIGH   (large pothole)
```

> **Note:** AI confidence ≠ severity. A pothole detected with 99% confidence can still be LOW severity if it's tiny.

### Priority (operational urgency)

```
score = (severity_numeric × 0.5) + (confidence × 0.3) + (area_ratio×100 × 0.2)

score < 1.5  → Low
score < 2.5  → Medium
score ≥ 2.5  → High
```

---

## Training a Real Model

### Step 1 — Prepare dataset

See [`dataset/README.md`](dataset/README.md) for dataset setup.

Quick option: Download from [Roboflow Universe](https://universe.roboflow.com/search?q=pothole) in YOLOv8 format.

### Step 2 — Train

```bash
python train.py --epochs 50 --copy-best
# Best weights → model/pothole_yolov8.pt automatically
```

### Step 3 — Validate

```bash
python validate.py
# Prints: mAP@0.5, mAP@0.5:0.95, Precision, Recall, F1
```

### Step 4 — Detect with real model

```bash
python detect.py --source path/to/image.jpg
# Uses model/pothole_yolov8.pt automatically (no --model flag needed)
```

---

## Python API

```python
from pothole_detector import PotholeDetector
from pothole_detector.visualize import draw_detections

# Load detector (uses real model if available, placeholder otherwise)
detector = PotholeDetector(model_path="model/pothole_yolov8.pt")

# Detect from file path
result = detector.detect("road.jpg")

print(f"Potholes found: {len(result.detections)}")
for det in result.detections:
    print(f"  {det.class_name}: conf={det.confidence:.2f} "
          f"severity={det.severity.value} priority={det.priority.value}")

# Save annotated image
annotated = draw_detections("road.jpg", result)
annotated.save("road_annotated.jpg")

# Full JSON output
import json
print(json.dumps(result.to_dict(), indent=2))
```

### Detection Output Schema

```python
@dataclass
class Detection:
    class_name: str          # "pothole"
    confidence: float        # 0.0–1.0
    bbox_norm: BBoxNorm      # x, y, w, h (normalised 0–1, top-left origin)
    bbox_pixels: BBoxPixels  # x1, y1, x2, y2 (absolute pixels)
    area_ratio: float        # fraction of image area (0–1)
    severity: SeverityLevel  # low | medium | high
    priority: PriorityLevel  # low | medium | high
```

---

## Android / Backend Integration

This module is **fully decoupled** from the backend and Android app.

For Android integration (Phase 3):
1. Export model to TFLite: `python -c "from ultralytics import YOLO; YOLO('model/pothole_yolov8.pt').export(format='tflite', int8=True)"`
2. Place `.tflite` file in the Android assets

For backend integration, this module's output JSON maps directly to the backend's `POST /api/reports/` form fields.
