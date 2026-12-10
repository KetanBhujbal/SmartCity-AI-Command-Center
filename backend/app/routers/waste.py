"""
Waste classification API router — independent of YOLOv8 pothole inference.

Endpoints:
  POST /waste/predict  — classify an uploaded image into one of 4 waste categories
  GET  /waste/info     — check loaded waste model metadata
"""
from fastapi import APIRouter, File, HTTPException, UploadFile, status
from pydantic import BaseModel, ConfigDict

from app.config import get_settings
from app.services.waste_inference import (
    InvalidWasteImageError,
    get_waste_model_info,
    predict_waste,
)
from app.utils.storage import ALLOWED_TYPES, MAX_BYTES

router = APIRouter(prefix="/waste", tags=["Waste Classification"])
settings = get_settings()


class WastePredictResponse(BaseModel):
    """Response returned by POST /api/v1/waste/predict."""
    model_config = ConfigDict(protected_namespaces=())
    predicted_class: str
    confidence: float
    probabilities: dict[str, float]
    low_confidence: bool
    confidence_threshold: float
    model_version: str
    inference_time_ms: float
    image_width: int
    image_height: int


@router.get("/info", summary="Get waste classifier model status")
def waste_model_info():
    """Return whether waste_model.h5 is loaded and its expected class order."""
    return get_waste_model_info()


@router.post(
    "/predict",
    response_model=WastePredictResponse,
    summary="Classify an uploaded waste photograph",
    description=(
        "Runs the MobileNetV2 waste classifier on an uploaded image (JPEG, PNG, or WebP) "
        "without creating a complaint. Returns predicted category, top confidence, all four "
        "class probabilities, and whether confidence is below the manual-review threshold."
    ),
)
async def predict_waste_image(
    image: UploadFile = File(..., description="Waste image (JPEG/PNG/WebP, max 10 MB)"),
):
    content_type = (image.content_type or "").lower()
    if content_type not in ALLOWED_TYPES:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=(
                f"Unsupported image type '{content_type}'. "
                f"Accepted: {sorted(ALLOWED_TYPES)}"
            ),
        )

    image_bytes = await image.read()
    if not image_bytes:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Uploaded image file is empty.",
        )

    if len(image_bytes) > MAX_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"Image exceeds maximum allowed size of {settings.max_image_size_mb} MB.",
        )

    try:
        result = predict_waste(image_bytes)
    except InvalidWasteImageError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc
    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc

    return WastePredictResponse(**result)
