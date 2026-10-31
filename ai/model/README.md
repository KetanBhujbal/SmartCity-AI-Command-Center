# Model Directory

Place your trained YOLOv8 model file here:

```
ai/model/pothole_yolov8.pt
```

## How to get a trained model

### Option 1 — Train your own (recommended for best accuracy)

```bash
cd ai
pip install -r requirements.txt

# Set up dataset first (see dataset/README.md)
python train.py --epochs 50 --copy-best
# best.pt is automatically copied to model/pothole_yolov8.pt
```

### Option 2 — Download a community-trained model

Search for pre-trained pothole detection YOLOv8 weights:
- Roboflow Universe: https://universe.roboflow.com/search?q=pothole
  (look for models with downloadable weights)
- Hugging Face Hub: search "pothole yolov8"

After downloading, rename and place the file as:
```
ai/model/pothole_yolov8.pt
```

## Placeholder Behavior

If `pothole_yolov8.pt` is **not present**, all scripts automatically fall back to
`yolov8n.pt` (COCO-pretrained, downloads from Ultralytics on first run).

> ⚠️ The COCO model detects 80 generic objects (cars, people, etc.) but **does NOT
> detect potholes**. It is only provided so the code can run for development/testing
> without a real model.

The output JSON will include a `"warning"` field when the placeholder is active:
```json
{
  "warning": "Using COCO placeholder model — not a pothole-specific model. ..."
}
```

## Supported Model Variants

Any standard Ultralytics YOLO model can be used:

| Model     | Size  | Speed | Accuracy | Recommended Use |
|-----------|-------|-------|----------|-----------------|
| yolov8n   | 3 MB  | ⚡⚡⚡   | ⭐⭐      | Mobile / Android on-device |
| yolov8s   | 11 MB | ⚡⚡    | ⭐⭐⭐     | Balanced |
| yolov8m   | 25 MB | ⚡     | ⭐⭐⭐⭐    | Server inference |
| yolov8l/x | 43+ MB| 🐢    | ⭐⭐⭐⭐⭐   | Best accuracy |

For Android on-device inference, export to TFLite after training:
```python
from ultralytics import YOLO
model = YOLO("model/pothole_yolov8.pt")
model.export(format="tflite", int8=True)
```
