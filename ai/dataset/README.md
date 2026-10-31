# Dataset Setup Guide

This directory holds the pothole detection dataset in **YOLOv8 format**.

## Required Directory Structure

```
ai/dataset/
├── data.yaml            ← dataset config (already created)
├── images/
│   ├── train/           ← training images (.jpg / .png)
│   ├── val/             ← validation images
│   └── test/            ← (optional) test images
└── labels/
    ├── train/           ← YOLO label files (.txt, one per image)
    ├── val/
    └── test/
```

## YOLO Label Format

Each `.txt` file corresponds to one image (same filename, different extension).

Each line in the file represents one object:
```
<class_id> <cx> <cy> <width> <height>
```

- All values are **normalised** to `[0, 1]` relative to image dimensions
- `cx`, `cy` = bounding box centre
- `width`, `height` = box dimensions
- `class_id` for potholes is always `0`

**Example** (`road_001.txt`):
```
0 0.512 0.634 0.230 0.181
0 0.278 0.412 0.145 0.120
```

## Recommended Dataset Sources

| Source | Link | Notes |
|--------|------|-------|
| Roboflow Universe — Pothole Detection | https://universe.roboflow.com/alex-hyijv/pothole-detection-yolov8 | YOLOv8 format, ready to use |
| Roboflow Universe — Road Damage | https://universe.roboflow.com/search?q=pothole | Many options |
| Kaggle — Pothole Dataset | https://www.kaggle.com/datasets/sovitrath/roadpotholes | Needs annotation conversion |

### Downloading from Roboflow (recommended)

1. Create a free account at [roboflow.com](https://roboflow.com)
2. Find the dataset and click **Download Dataset**
3. Choose **YOLOv8** format
4. Extract the ZIP into `ai/dataset/`
5. The downloaded `data.yaml` will replace the template — verify paths are correct

## Annotation Tips (if annotating your own data)

- Use [Label Studio](https://labelstud.io/) or [Roboflow Annotate](https://roboflow.com/annotate)
- Draw tight bounding boxes around the pothole pit — not the road damage around it
- Minimum recommended: **500 images** (mix of lighting, weather, road types)
- Recommended split: 80% train / 15% val / 5% test

## Augmentation

Ultralytics automatically applies the following augmentations during training:
- Horizontal flip, mosaic, mixup
- HSV colour jitter, scale, translate

You can customise augmentation in `train.py` by passing `augment=True/False` or by 
adding a custom `augment.yaml`.
