"""
train.py — Fine-tune YOLOv8 on the pothole dataset.

Usage
-----
  # Basic training (YOLOv8n, 50 epochs)
  python train.py

  # Custom config
  python train.py --model yolov8s.pt --epochs 100 --imgsz 640 --batch 16

  # Resume interrupted training
  python train.py --resume runs/detect/pothole_yolov8n/weights/last.pt

Output
------
  runs/detect/pothole_<model>/
    weights/
      best.pt    ← best checkpoint (use this for inference)
      last.pt    ← last epoch checkpoint
    results.csv
    confusion_matrix.png
    PR_curve.png
    ...

After training, copy best weights:
  cp runs/detect/pothole_yolov8n/weights/best.pt model/pothole_yolov8.pt
"""
from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

# Allow running from ai/ directory
sys.path.insert(0, str(Path(__file__).parent))

_DEFAULT_DATA    = "dataset/data.yaml"
_DEFAULT_MODEL   = "yolov8n.pt"
_DEFAULT_EPOCHS  = 50
_DEFAULT_IMGSZ   = 640
_DEFAULT_BATCH   = 16
_DEFAULT_PROJECT = "runs/detect"
_OUTPUT_MODEL    = "model/pothole_yolov8.pt"


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Fine-tune YOLOv8 on the pothole dataset.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    p.add_argument("--data",    default=_DEFAULT_DATA,   help=f"Dataset YAML (default: {_DEFAULT_DATA})")
    p.add_argument("--model",   default=_DEFAULT_MODEL,  help=f"Base model (default: {_DEFAULT_MODEL}). Use yolov8s/m/l/x for larger models.")
    p.add_argument("--epochs",  type=int, default=_DEFAULT_EPOCHS, help=f"Training epochs (default: {_DEFAULT_EPOCHS})")
    p.add_argument("--imgsz",   type=int, default=_DEFAULT_IMGSZ,  help=f"Input image size (default: {_DEFAULT_IMGSZ})")
    p.add_argument("--batch",   type=int, default=_DEFAULT_BATCH,  help=f"Batch size (default: {_DEFAULT_BATCH}, use -1 for auto)")
    p.add_argument("--device",  default="",              help="Device: 'cpu', 'cuda', 'mps', '' for auto")
    p.add_argument("--project", default=_DEFAULT_PROJECT, help=f"Output project dir (default: {_DEFAULT_PROJECT})")
    p.add_argument("--name",    default=None,            help="Run name (default: pothole_<model>)")
    p.add_argument("--resume",  default=None,            help="Resume from checkpoint .pt file")
    p.add_argument("--copy-best", action="store_true",   help=f"After training, copy best.pt → {_OUTPUT_MODEL}")
    p.add_argument("--workers", type=int, default=4,     help="Dataloader workers (default: 4, use 0 on Windows)")
    p.add_argument("--patience", type=int, default=20,   help="Early stopping patience (default: 20)")
    return p


def main() -> None:
    args = build_parser().parse_args()

    # Validate dataset YAML
    data_path = Path(args.data)
    if not data_path.exists():
        print(
            f"Error: dataset config not found: {data_path}\n\n"
            "Please set up your dataset first:\n"
            "  1. Collect pothole images into dataset/images/train/ and dataset/images/val/\n"
            "  2. Create YOLO label files in dataset/labels/train/ and dataset/labels/val/\n"
            "  3. Verify dataset/data.yaml has correct paths\n\n"
            "See dataset/README.md for full instructions.",
            file=sys.stderr,
        )
        sys.exit(1)

    try:
        from ultralytics import YOLO
    except ImportError:
        print("Error: ultralytics not installed. Run: pip install ultralytics", file=sys.stderr)
        sys.exit(1)

    # Determine run name
    model_stem = Path(args.model).stem
    run_name = args.name or f"pothole_{model_stem}"

    print(f"\n{'='*60}")
    print(f"  Pothole YOLOv8 Training")
    print(f"{'='*60}")
    print(f"  Base model : {args.model}")
    print(f"  Dataset    : {args.data}")
    print(f"  Epochs     : {args.epochs}")
    print(f"  Image size : {args.imgsz}")
    print(f"  Batch size : {args.batch}")
    print(f"  Output     : {args.project}/{run_name}")
    print(f"{'='*60}\n")

    if args.resume:
        print(f"  Resuming from: {args.resume}\n")
        model = YOLO(args.resume)
    else:
        model = YOLO(args.model)

    train_kwargs = dict(
        data=str(data_path),
        epochs=args.epochs,
        imgsz=args.imgsz,
        batch=args.batch,
        project=args.project,
        name=run_name,
        patience=args.patience,
        workers=args.workers,
        exist_ok=True,   # don't fail if run dir exists
        verbose=True,
    )
    if args.device:
        train_kwargs["device"] = args.device

    results = model.train(**train_kwargs)

    best_pt = Path(args.project) / run_name / "weights" / "best.pt"
    print(f"\n✓ Training complete.")
    print(f"  Best weights: {best_pt}")

    if args.copy_best:
        out = Path(_OUTPUT_MODEL)
        out.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(best_pt, out)
        print(f"  Copied best.pt → {out}")

    print(
        f"\nNext steps:\n"
        f"  Validate:  python validate.py --model {best_pt}\n"
        f"  Detect:    python detect.py   --model {best_pt} --source <image>\n"
        f"  Deploy:    cp {best_pt} model/pothole_yolov8.pt"
    )


if __name__ == "__main__":
    main()
