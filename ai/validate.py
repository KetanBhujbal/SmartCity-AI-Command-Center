"""
validate.py — Evaluate a trained YOLOv8 pothole model on the validation set.

Usage
-----
  # Validate with the real pothole model
  python validate.py --model model/pothole_yolov8.pt

  # Validate a specific training checkpoint
  python validate.py --model runs/detect/pothole_yolov8n/weights/best.pt

  # Validate on test split
  python validate.py --model model/pothole_yolov8.pt --split test

Output (printed to stdout)
--------------------------
  mAP@0.5       : 0.742
  mAP@0.5:0.95  : 0.431
  Precision      : 0.811
  Recall         : 0.689
  F1             : 0.745
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

_DEFAULT_DATA  = "dataset/data.yaml"
_DEFAULT_MODEL = "model/pothole_yolov8.pt"
_DEFAULT_IMGSZ = 640
_DEFAULT_BATCH = 16


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Validate a YOLOv8 pothole model.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    p.add_argument("--model",  default=_DEFAULT_MODEL, help=f"Model .pt path (default: {_DEFAULT_MODEL})")
    p.add_argument("--data",   default=_DEFAULT_DATA,  help=f"Dataset YAML (default: {_DEFAULT_DATA})")
    p.add_argument("--imgsz",  type=int, default=_DEFAULT_IMGSZ, help=f"Image size (default: {_DEFAULT_IMGSZ})")
    p.add_argument("--batch",  type=int, default=_DEFAULT_BATCH, help=f"Batch size (default: {_DEFAULT_BATCH})")
    p.add_argument("--device", default="",  help="Device: 'cpu', 'cuda', 'mps', '' for auto")
    p.add_argument("--split",  default="val", choices=["val", "test", "train"], help="Dataset split to validate on (default: val)")
    p.add_argument("--save-json", action="store_true", help="Save COCO-format JSON results")
    p.add_argument("--plots",  action="store_true", default=True, help="Generate PR/confusion matrix plots (default: True)")
    return p


def main() -> None:
    args = build_parser().parse_args()

    model_path = Path(args.model)
    if not model_path.exists():
        print(
            f"Error: model not found: {model_path}\n\n"
            "Train a model first:\n"
            "  python train.py --epochs 50 --copy-best\n\n"
            "Or provide a path to an existing .pt file:\n"
            "  python validate.py --model runs/detect/pothole_yolov8n/weights/best.pt",
            file=sys.stderr,
        )
        sys.exit(1)

    data_path = Path(args.data)
    if not data_path.exists():
        print(f"Error: dataset config not found: {data_path}", file=sys.stderr)
        sys.exit(1)

    try:
        from ultralytics import YOLO
    except ImportError:
        print("Error: ultralytics not installed. Run: pip install ultralytics", file=sys.stderr)
        sys.exit(1)

    print(f"\n{'='*60}")
    print(f"  Pothole YOLOv8 Validation")
    print(f"{'='*60}")
    print(f"  Model  : {model_path}")
    print(f"  Dataset: {args.data}")
    print(f"  Split  : {args.split}")
    print(f"{'='*60}\n")

    model = YOLO(str(model_path))

    val_kwargs = dict(
        data=str(data_path),
        imgsz=args.imgsz,
        batch=args.batch,
        split=args.split,
        save_json=args.save_json,
        plots=args.plots,
        verbose=True,
    )
    if args.device:
        val_kwargs["device"] = args.device

    metrics = model.val(**val_kwargs)

    # Print key metrics in a readable table
    print(f"\n{'='*60}")
    print(f"  Validation Results ({args.split} split)")
    print(f"{'='*60}")
    try:
        map50    = metrics.box.map50
        map5095  = metrics.box.map
        prec     = metrics.box.mp
        recall   = metrics.box.mr
        f1 = 2 * prec * recall / (prec + recall + 1e-9)

        print(f"  mAP@0.5       : {map50:.4f}")
        print(f"  mAP@0.5:0.95  : {map5095:.4f}")
        print(f"  Precision      : {prec:.4f}")
        print(f"  Recall         : {recall:.4f}")
        print(f"  F1             : {f1:.4f}")
    except AttributeError:
        print("  (Metrics structure unavailable — check ultralytics version)")
    print(f"{'='*60}\n")


if __name__ == "__main__":
    main()
