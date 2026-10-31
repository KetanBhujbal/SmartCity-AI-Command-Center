"""
Visualisation helpers for pothole detections.

draw_detections(image, result) → annotated PIL Image

Colour coding:
  low    → green  (#22c55e)
  medium → amber  (#f59e0b)
  high   → red    (#ef4444)
"""
from __future__ import annotations

from typing import Union
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from .models import DetectionResult, SeverityLevel

# Severity → RGB colour mapping
_SEVERITY_COLORS: dict[SeverityLevel, tuple[int, int, int]] = {
    SeverityLevel.low:    (34, 197, 94),    # green
    SeverityLevel.medium: (245, 158, 11),   # amber
    SeverityLevel.high:   (239, 68, 68),    # red
}

_BOX_LINE_WIDTH = 3
_LABEL_PADDING = 4
_FONT_SIZE = 16


def draw_detections(
    image: Union[str, Path, Image.Image],
    result: DetectionResult,
    show_confidence: bool = True,
    show_severity: bool = True,
) -> Image.Image:
    """
    Draw bounding boxes and labels on the image for all detections.

    Parameters
    ----------
    image            : source image (path or PIL Image)
    result           : DetectionResult from PotholeDetector.detect()
    show_confidence  : include confidence % in label
    show_severity    : include severity level in label

    Returns
    -------
    Annotated PIL Image (RGBA)
    """
    if isinstance(image, (str, Path)):
        img = Image.open(image).convert("RGBA")
    else:
        img = image.convert("RGBA")

    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    # Try to load a system font; fall back to PIL default
    font = _get_font(_FONT_SIZE)
    small_font = _get_font(max(10, _FONT_SIZE - 4))

    for det in result.detections:
        color = _SEVERITY_COLORS.get(det.severity, (100, 100, 255))
        color_a = (*color, 200)   # semi-transparent for fill

        x1 = det.bbox_pixels.x1
        y1 = det.bbox_pixels.y1
        x2 = det.bbox_pixels.x2
        y2 = det.bbox_pixels.y2

        # Box
        draw.rectangle([x1, y1, x2, y2], outline=(*color, 255), width=_BOX_LINE_WIDTH)

        # Semi-transparent fill
        draw.rectangle([x1 + _BOX_LINE_WIDTH, y1 + _BOX_LINE_WIDTH,
                        x2 - _BOX_LINE_WIDTH, y2 - _BOX_LINE_WIDTH],
                       fill=(*color, 30))

        # Label
        parts = [det.class_name]
        if show_confidence:
            parts.append(f"{det.confidence:.0%}")
        if show_severity:
            parts.append(det.severity.value.upper())
        label = "  ".join(parts)

        # Label background
        bbox_text = draw.textbbox((x1, y1), label, font=font)
        text_w = bbox_text[2] - bbox_text[0]
        text_h = bbox_text[3] - bbox_text[1]
        label_y = max(0, y1 - text_h - _LABEL_PADDING * 2)

        draw.rectangle(
            [x1, label_y, x1 + text_w + _LABEL_PADDING * 2, label_y + text_h + _LABEL_PADDING * 2],
            fill=color_a,
        )
        draw.text(
            (x1 + _LABEL_PADDING, label_y + _LABEL_PADDING),
            label,
            fill=(255, 255, 255, 255),
            font=font,
        )

    # Watermark if placeholder
    if result.model_is_placeholder:
        _draw_watermark(draw, img.size, small_font)

    composited = Image.alpha_composite(img, overlay)
    return composited.convert("RGB")


def _get_font(size: int) -> ImageFont.ImageFont:
    """Try to load a truetype font; fall back to PIL default."""
    font_candidates = [
        "DejaVuSans.ttf",
        "Arial.ttf",
        "arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    for path in font_candidates:
        try:
            return ImageFont.truetype(path, size)
        except (OSError, IOError):
            continue
    return ImageFont.load_default()


def _draw_watermark(draw: ImageDraw.ImageDraw, img_size: tuple, font) -> None:
    """Draw a placeholder warning watermark in the corner."""
    msg = "⚠ PLACEHOLDER MODEL"
    draw.text((8, 8), msg, fill=(255, 200, 0, 220), font=font)
