#!/usr/bin/env python3
"""
Export YOLOv8n to TFLite for the Android app.

Usage:
    python scripts/export_tflite.py                  # COCO placeholder
    python scripts/export_tflite.py --model pothole  # trained pothole model
"""
import argparse
import shutil
import sys
from pathlib import Path

ASSETS_DIR = Path(__file__).parent.parent / "android" / "app" / "src" / "main" / "assets"

def export_placeholder():
    """Export COCO-pretrained yolov8n as placeholder."""
    try:
        from ultralytics import YOLO
    except ImportError:
        print("ERROR: ultralytics not installed. Run: pip install ultralytics")
        sys.exit(1)

    print("Exporting yolov8n (COCO placeholder)...")
    model = YOLO("yolov8n.pt")
    export_result = model.export(format="tflite", imgsz=640, end2end=False)
    print(f"Export result: {export_result}")

    # Locate the exported file
    tflite_path = None
    for candidate in [
        Path("yolov8n_saved_model") / "yolov8n_float32.tflite",
        Path("yolov8n_float32.tflite"),
        Path(str(export_result)) if export_result else None,
    ]:
        if candidate and candidate.exists():
            tflite_path = candidate
            break

    if tflite_path is None:
        # Try to find it
        found = list(Path(".").rglob("*yolov8n*.tflite"))
        if found:
            tflite_path = found[0]

    if tflite_path is None:
        print("ERROR: Could not find exported .tflite file")
        sys.exit(1)

    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    dest = ASSETS_DIR / "yolov8n.tflite"
    shutil.copy2(tflite_path, dest)
    size_mb = dest.stat().st_size / 1024 / 1024
    print(f"✅ Copied to {dest} ({size_mb:.1f} MB)")


def export_pothole(model_path: str):
    """Export trained pothole model."""
    try:
        from ultralytics import YOLO
    except ImportError:
        print("ERROR: ultralytics not installed. Run: pip install ultralytics")
        sys.exit(1)

    p = Path(model_path)
    if not p.exists():
        print(f"ERROR: Model not found: {model_path}")
        sys.exit(1)

    print(f"Exporting {model_path} to TFLite...")
    model = YOLO(str(p))
    export_result = model.export(format="tflite", imgsz=640)

    found = list(Path(".").rglob("*.tflite"))
    if not found:
        print("ERROR: No .tflite file found after export")
        sys.exit(1)

    tflite_path = max(found, key=lambda f: f.stat().st_mtime)

    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    dest = ASSETS_DIR / "pothole_yolov8.tflite"
    shutil.copy2(tflite_path, dest)
    size_mb = dest.stat().st_size / 1024 / 1024
    print(f"✅ Real pothole model copied to {dest} ({size_mb:.1f} MB)")
    print("Remove the ⚠️ placeholder banner will disappear from the app automatically.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Export YOLOv8 to TFLite for Android")
    parser.add_argument("--model", default="placeholder",
                        help="'placeholder' or path to .pt pothole model")
    args = parser.parse_args()

    if args.model == "placeholder":
        export_placeholder()
    else:
        export_pothole(args.model)
