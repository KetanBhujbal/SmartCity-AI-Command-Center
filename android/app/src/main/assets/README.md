# TFLite Model Assets

Place the following TFLite model files in this directory:

## Files expected

| File | Status | Description |
|------|--------|-------------|
| `pothole_yolov8.tflite` | **Required for production** | Trained pothole-specific YOLO model |
| `yolov8n.tflite` | Placeholder (auto-loaded if real model absent) | COCO-pretrained YOLOv8n — detects general objects |

## How to export `yolov8n.tflite` (placeholder)

Run from the project root:

```bash
pip install ultralytics
python -c "
from ultralytics import YOLO
model = YOLO('yolov8n.pt')
model.export(format='tflite', imgsz=640)
# Outputs: yolov8n_saved_model/yolov8n_float32.tflite
"
# Then rename:
cp yolov8n_saved_model/yolov8n_float32.tflite android/app/src/main/assets/yolov8n.tflite
```

## How to export your trained `pothole_yolov8.tflite`

After training with `python ai/train.py`:

```bash
python -c "
from ultralytics import YOLO
model = YOLO('ai/models/pothole_yolov8.pt')
model.export(format='tflite', imgsz=640)
"
cp <output>.tflite android/app/src/main/assets/pothole_yolov8.tflite
```

## Model I/O (YOLOv8 TFLite)

- **Input**: `[1, 640, 640, 3]` float32 (RGB, normalised 0-1)
- **Output**: `[1, 84, 8400]` float32 for COCO (4 box coords + 80 class scores × 8400 anchors)
- **For pothole model**: output is `[1, 5, 8400]` (4 coords + 1 class)

## App behavior without model files

The app will show an error if **no** `.tflite` file is found. Ensure at minimum `yolov8n.tflite` is present.
