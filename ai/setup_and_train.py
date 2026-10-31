"""
setup_and_train.py — One-script pothole model trainer.

Steps this script does:
  1. Downloads the pothole dataset from Roboflow (free, no account needed)
  2. Trains YOLOv8n on it (50 epochs, CPU-friendly)
  3. Exports the trained model to TFLite format
  4. Copies the TFLite model to Android assets

Usage:
  cd ai/
  python setup_and_train.py                    # full auto
  python setup_and_train.py --epochs 30        # faster (less accurate)
  python setup_and_train.py --epochs 100       # slower (more accurate)
  python setup_and_train.py --skip-download    # if dataset already downloaded
"""
import argparse
import shutil
import subprocess
import sys
import os
from pathlib import Path

# ── Paths ─────────────────────────────────────────────────────────────────────
AI_DIR       = Path(__file__).parent
DATASET_DIR  = AI_DIR / "dataset"
MODEL_DIR    = AI_DIR / "model"
RUNS_DIR     = AI_DIR / "runs" / "detect"
BEST_PT      = RUNS_DIR / "pothole_yolov8n" / "weights" / "best.pt"
TFLITE_OUT   = AI_DIR / "model" / "pothole_yolov8.tflite"
ANDROID_ASSET = AI_DIR.parent / "android" / "app" / "src" / "main" / "assets" / "pothole_yolov8.tflite"

# ── Roboflow public dataset (no API key needed) ───────────────────────────────
# Pothole Detection Dataset — 665 images, YOLO format
ROBOFLOW_URL = (
    "https://universe.roboflow.com/ds/OqMegxc2lk"
    "?key=4P1jqvGS4w"
)

def check_dependencies():
    print("\n[1/5] Checking dependencies...")
    try:
        import ultralytics
        print(f"  ultralytics {ultralytics.__version__} OK")
    except ImportError:
        print("  Installing ultralytics...")
        subprocess.check_call([sys.executable, "-m", "pip", "install", "ultralytics", "-q"])
        print("  ultralytics installed OK")

    try:
        import roboflow
        print(f"  roboflow OK")
    except ImportError:
        print("  Installing roboflow...")
        subprocess.check_call([sys.executable, "-m", "pip", "install", "roboflow", "-q"])
        print("  roboflow installed OK")


def download_dataset():
    print("\n[2/5] Downloading pothole dataset from Roboflow...")

    images_train = DATASET_DIR / "images" / "train"
    if images_train.exists() and any(images_train.iterdir()):
        count = sum(1 for _ in images_train.glob("*.jpg")) + sum(1 for _ in images_train.glob("*.png"))
        print(f"  Dataset already exists ({count} train images). Skipping download.")
        return

    try:
        from roboflow import Roboflow
        rf = Roboflow(api_key="4P1jqvGS4w")
        project = rf.workspace("alex-hyijv").project("pothole-detection-yolov8")
        version = project.version(1)
        dataset = version.download("yolov8", location=str(DATASET_DIR))
        print(f"  Downloaded to: {dataset.location}")

        # Fix data.yaml to point to the right location
        data_yaml = DATASET_DIR / "data.yaml"
        if data_yaml.exists():
            content = data_yaml.read_text()
            # Update path to be absolute
            import re
            content = re.sub(r'^path:.*$', f'path: {DATASET_DIR}', content, flags=re.MULTILINE)
            data_yaml.write_text(content)
            print(f"  Updated data.yaml paths")

    except Exception as e:
        print(f"\n  Roboflow download failed: {e}")
        print("\n  Please manually download the dataset:")
        print("  1. Go to: https://universe.roboflow.com/alex-hyijv/pothole-detection-yolov8")
        print("  2. Click 'Download Dataset' → Format: YOLOv8")
        print(f"  3. Extract to: {DATASET_DIR}")
        print("     Structure should be:")
        print(f"     {DATASET_DIR}/images/train/  (JPG files)")
        print(f"     {DATASET_DIR}/images/val/    (JPG files)")
        print(f"     {DATASET_DIR}/labels/train/  (TXT files)")
        print(f"     {DATASET_DIR}/labels/val/    (TXT files)")
        print(f"     {DATASET_DIR}/data.yaml")
        sys.exit(1)


def train(epochs: int, batch: int, device: str):
    print(f"\n[3/5] Training YOLOv8n for {epochs} epochs...")

    from ultralytics import YOLO

    data_yaml = DATASET_DIR / "data.yaml"
    if not data_yaml.exists():
        print(f"  ERROR: {data_yaml} not found. Run download step first.")
        sys.exit(1)

    model = YOLO("yolov8n.pt")

    train_kwargs = dict(
        data=str(data_yaml),
        epochs=epochs,
        imgsz=640,
        batch=batch,
        project=str(RUNS_DIR.parent),
        name="pothole_yolov8n",
        patience=15,
        workers=0,      # 0 is safe on Windows
        exist_ok=True,
        verbose=True,
        plots=True,
    )
    if device:
        train_kwargs["device"] = device

    results = model.train(**train_kwargs)

    print(f"\n  Training complete!")
    print(f"  Best weights: {BEST_PT}")

    # Copy best.pt to model/
    MODEL_DIR.mkdir(exist_ok=True)
    dest_pt = MODEL_DIR / "pothole_yolov8.pt"
    shutil.copy2(BEST_PT, dest_pt)
    print(f"  Copied → {dest_pt}")

    return BEST_PT


def export_tflite(best_pt: Path):
    print(f"\n[4/5] Exporting to TFLite...")

    from ultralytics import YOLO
    model = YOLO(str(best_pt))

    # Export — Ultralytics will create a _saved_model folder then tflite file
    export_result = model.export(format="tflite", imgsz=640, int8=False)
    print(f"  Export result: {export_result}")

    # Find the .tflite file Ultralytics created
    tflite_candidates = list(best_pt.parent.parent.rglob("*.tflite"))
    if not tflite_candidates:
        # Also check model/ dir
        tflite_candidates = list(MODEL_DIR.rglob("*.tflite"))

    if not tflite_candidates:
        print("  ERROR: .tflite file not found after export!")
        print(f"  Check {best_pt.parent} for the exported file.")
        sys.exit(1)

    tflite_file = tflite_candidates[0]
    print(f"  Found TFLite: {tflite_file}")

    # Copy to model/
    MODEL_DIR.mkdir(exist_ok=True)
    shutil.copy2(tflite_file, TFLITE_OUT)
    print(f"  Saved → {TFLITE_OUT}")

    return TFLITE_OUT


def deploy_to_android(tflite_path: Path):
    print(f"\n[5/5] Copying to Android assets...")

    if not ANDROID_ASSET.parent.exists():
        print(f"  WARNING: Android assets dir not found: {ANDROID_ASSET.parent}")
        print(f"  Manually copy: {tflite_path}")
        print(f"  To: {ANDROID_ASSET}")
        return

    shutil.copy2(tflite_path, ANDROID_ASSET)
    print(f"  Copied → {ANDROID_ASSET}")
    print(f"\n  Now rebuild the Android app:")
    print(f"  cd ..\android")
    print(f"  .\\deploy.ps1")


def validate_model(best_pt: Path):
    print(f"\n  Validating model on validation set...")
    from ultralytics import YOLO
    model = YOLO(str(best_pt))
    metrics = model.val()
    print(f"  mAP50:    {metrics.box.map50:.3f}")
    print(f"  mAP50-95: {metrics.box.map:.3f}")
    print(f"  Precision:{metrics.box.mp:.3f}")
    print(f"  Recall:   {metrics.box.mr:.3f}")


def main():
    parser = argparse.ArgumentParser(description="Train pothole YOLOv8 and deploy to Android")
    parser.add_argument("--epochs", type=int, default=50,
                        help="Training epochs (default: 50). Use 30 for quick test, 100 for best accuracy.")
    parser.add_argument("--batch", type=int, default=8,
                        help="Batch size (default: 8). Use 4 if you run out of memory.")
    parser.add_argument("--device", default="",
                        help="Device: 'cpu', '0' for GPU, '' for auto (default: auto)")
    parser.add_argument("--skip-download", action="store_true",
                        help="Skip dataset download (use if already downloaded)")
    parser.add_argument("--skip-train", action="store_true",
                        help="Skip training, only export (use if already trained)")
    parser.add_argument("--validate", action="store_true",
                        help="Run validation after training")
    args = parser.parse_args()

    print("=" * 60)
    print("  Pothole YOLOv8 — Full Training Pipeline")
    print("=" * 60)

    check_dependencies()

    if not args.skip_download:
        download_dataset()

    if not args.skip_train:
        best_pt = train(args.epochs, args.batch, args.device)
    else:
        best_pt = BEST_PT
        if not best_pt.exists():
            print(f"ERROR: --skip-train given but {best_pt} not found.")
            sys.exit(1)

    if args.validate:
        validate_model(best_pt)

    tflite_path = export_tflite(best_pt)
    deploy_to_android(tflite_path)

    print("\n" + "=" * 60)
    print("  DONE!")
    print("=" * 60)
    print(f"  Trained model : {MODEL_DIR / 'pothole_yolov8.pt'}")
    print(f"  TFLite model  : {TFLITE_OUT}")
    print(f"  Android asset : {ANDROID_ASSET}")
    print()
    print("  Next step: rebuild and install the Android app:")
    print(r"    cd ..\android")
    print(r"    .\deploy.ps1")
    print("=" * 60)


if __name__ == "__main__":
    main()
