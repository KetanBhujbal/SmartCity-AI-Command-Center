"""
detect.py — Single-image or batch pothole detection CLI.

Usage
-----
  # Detect on one image (prints JSON to stdout)
  python detect.py --source path/to/road.jpg

  # Detect with a real pothole model
  python detect.py --model model/pothole_yolov8.pt --source path/to/road.jpg

  # Save annotated image alongside source
  python detect.py --source path/to/road.jpg --save

  # Detect on all images in a directory
  python detect.py --source path/to/images/

  # Strict mode: raise error if model file doesn't exist
  python detect.py --model model/pothole_yolov8.pt --source img.jpg --strict

Output (JSON on stdout)
-----------------------
  {
    "image": "road.jpg",
    "image_width": 1280,
    "image_height": 720,
    "has_pothole": true,
    "detections": [
      {
        "class_name": "pothole",
        "confidence": 0.87,
        "bbox_norm":   {"x": 0.3,  "y": 0.4,  "w": 0.2,  "h": 0.15},
        "bbox_pixels": {"x1": 192, "y1": 256, "x2": 320, "y2": 352},
        "area_ratio": 0.03,
        "severity": "medium",
        "priority": "medium"
      }
    ],
    "inference_time_ms": 42.1,
    "model": "model/pothole_yolov8.pt"
  }
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

# Allow running from ai/ directory directly
sys.path.insert(0, str(Path(__file__).parent))

from pothole_detector import PotholeDetector, ModelNotFoundError
from pothole_detector.visualize import draw_detections

_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tiff"}


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Run YOLOv8 pothole detection on images.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    p.add_argument(
        "--source", "-s",
        required=True,
        help="Path to image file or directory of images.",
    )
    p.add_argument(
        "--model", "-m",
        default=None,
        help=(
            "Path to YOLOv8 .pt model (default: auto-detect model/pothole_yolov8.pt, "
            "falling back to yolov8n.pt placeholder)."
        ),
    )
    p.add_argument(
        "--conf",
        type=float,
        default=0.25,
        help="Confidence threshold (0.0–1.0). Default: 0.25",
    )
    p.add_argument(
        "--device",
        default="",
        help="Inference device: 'cpu', 'cuda', 'mps', or '' for auto. Default: ''",
    )
    p.add_argument(
        "--save",
        action="store_true",
        help="Save annotated image(s) to <source>_annotated.<ext>",
    )
    p.add_argument(
        "--strict",
        action="store_true",
        help="Raise error if specified model file does not exist (no placeholder fallback).",
    )
    p.add_argument(
        "--pretty",
        action="store_true",
        default=True,
        help="Pretty-print JSON output (default: True).",
    )
    return p


def resolve_model_path(model_arg: str | None) -> str | None:
    """Auto-detect the real pothole model if it exists."""
    if model_arg:
        return model_arg
    default = Path(__file__).parent / "model" / "pothole_yolov8.pt"
    if default.exists():
        return str(default)
    return None   # will use placeholder


def collect_images(source: str) -> list[Path]:
    p = Path(source)
    if p.is_file():
        return [p]
    elif p.is_dir():
        images = [f for f in p.iterdir() if f.suffix.lower() in _IMAGE_EXTENSIONS]
        if not images:
            print(f"⚠  No images found in {p}", file=sys.stderr)
        return sorted(images)
    else:
        print(f"Error: source path does not exist: {source}", file=sys.stderr)
        sys.exit(1)


def main() -> None:
    args = build_parser().parse_args()

    model_path = resolve_model_path(args.model)
    allow_placeholder = not args.strict

    try:
        detector = PotholeDetector(
            model_path=model_path,
            conf_threshold=args.conf,
            device=args.device,
            allow_placeholder=allow_placeholder,
        )
    except ModelNotFoundError as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)

    if detector.is_placeholder:
        print(
            "\n⚠  WARNING: Using COCO placeholder model (yolov8n.pt).\n"
            "   This model is NOT trained on potholes.\n"
            "   Place your trained model at: ai/model/pothole_yolov8.pt\n",
            file=sys.stderr,
        )

    images = collect_images(args.source)
    results = []

    for img_path in images:
        result = detector.detect(img_path)
        result_dict = result.to_dict()
        results.append(result_dict)

        # Save annotated image if requested
        if args.save:
            annotated = draw_detections(img_path, result)
            out_path = img_path.with_stem(img_path.stem + "_annotated")
            annotated.save(out_path)
            print(f"  Saved annotated image → {out_path}", file=sys.stderr)

    # Output
    if len(results) == 1:
        output = results[0]
    else:
        output = results

    indent = 2 if args.pretty else None
    print(json.dumps(output, indent=indent))


if __name__ == "__main__":
    main()
