"""
Image storage utilities.

Saves uploaded images to the local filesystem under settings.upload_dir.
Returns the relative URL and image dimensions (width, height in pixels).

To swap to S3/GCS in production: replace save_image() with an S3 upload
and return the S3 URL; the rest of the codebase stays the same.
"""
import io
import uuid
from pathlib import Path
from typing import Optional

import aiofiles
from fastapi import UploadFile, HTTPException, status
from PIL import Image as PILImage, UnidentifiedImageError

from app.config import get_settings

settings = get_settings()

# Allowed MIME types for uploaded images
ALLOWED_TYPES: set[str] = {
    "image/jpeg",
    "image/jpg",
    "image/png",
    "image/webp",
}

# Extension map: mime → file extension
MIME_TO_EXT: dict[str, str] = {
    "image/jpeg": "jpg",
    "image/jpg":  "jpg",
    "image/png":  "png",
    "image/webp": "webp",
}

MAX_BYTES: int = int(settings.max_image_size_mb * 1024 * 1024)


def get_upload_dir() -> Path:
    """Return the upload directory path, creating it if needed."""
    p = Path(settings.upload_dir)
    p.mkdir(parents=True, exist_ok=True)
    return p


async def save_image(file: UploadFile) -> tuple[str, int, int]:
    """
    Validate and save an uploaded image to disk.

    Validation:
    - Content-Type must be JPEG, PNG, or WebP
    - File size ≤ max_image_size_mb
    - Must be a valid image (Pillow can decode it)

    Returns:
        (relative_url, width_px, height_px)
        e.g. ("/uploads/abc123.jpg", 1280, 720)

    Raises:
        HTTPException 415: wrong content type
        HTTPException 413: too large
        HTTPException 422: invalid image data
    """
    # 1. Check MIME type (client-reported)
    content_type = (file.content_type or "").lower()
    if content_type not in ALLOWED_TYPES:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=(
                f"Unsupported image type '{content_type}'. "
                f"Accepted: {sorted(ALLOWED_TYPES)}"
            ),
        )

    # 2. Read and check size
    contents: bytes = await file.read()
    if len(contents) == 0:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Uploaded image file is empty.",
        )
    if len(contents) > MAX_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=(
                f"Image too large ({len(contents) // 1024} KB). "
                f"Maximum: {settings.max_image_size_mb} MB."
            ),
        )

    # 3. Validate with Pillow (catches corrupted files regardless of Content-Type)
    try:
        img = PILImage.open(io.BytesIO(contents))
        img_width, img_height = img.size
        img.verify()   # checks for truncation / corruption
    except UnidentifiedImageError:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="File is not a valid image (could not decode).",
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Image validation failed: {exc}",
        )

    # 4. Re-open to get dimensions (verify() closes the file)
    try:
        img2 = PILImage.open(io.BytesIO(contents))
        img_width, img_height = img2.size
    except Exception:
        img_width, img_height = 0, 0  # fallback; caller will use form-provided dims

    # 5. Determine extension and generate unique filename
    ext = MIME_TO_EXT.get(content_type, "jpg")
    filename = f"{uuid.uuid4()}.{ext}"
    file_path = get_upload_dir() / filename

    # 6. Write to disk
    async with aiofiles.open(file_path, "wb") as f:
        await f.write(contents)

    relative_url = f"/uploads/{filename}"
    return relative_url, img_width, img_height


async def save_image_from_bytes(
    image_bytes: bytes,
    content_type: str,
    filename_hint: str = "image.jpg",
) -> tuple[str, int, int]:
    """
    Validate and save raw image bytes to disk.

    Same validation as save_image() but accepts bytes directly instead of an
    UploadFile object. Used when the bytes have already been read (e.g. for
    duplicate detection) to avoid re-reading and to avoid the UploadFile
    .content_type setter restriction in modern FastAPI/Starlette.

    Returns:
        (relative_url, width_px, height_px)
    """
    # 1. Check MIME type
    content_type = (content_type or "").lower()
    if content_type not in ALLOWED_TYPES:
        # Try to auto-detect from bytes if type is missing
        try:
            img_probe = PILImage.open(io.BytesIO(image_bytes))
            fmt = (img_probe.format or "JPEG").upper()
            content_type = f"image/{fmt.lower()}"
        except Exception:
            pass
        if content_type not in ALLOWED_TYPES:
            raise HTTPException(
                status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                detail=f"Unsupported image type '{content_type}'. Accepted: {sorted(ALLOWED_TYPES)}",
            )

    # 2. Check size
    if len(image_bytes) == 0:
        raise HTTPException(status_code=422, detail="Image is empty.")
    if len(image_bytes) > MAX_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"Image too large ({len(image_bytes) // 1024} KB). Max: {settings.max_image_size_mb} MB.",
        )

    # 3. Validate and get dimensions
    try:
        img = PILImage.open(io.BytesIO(image_bytes))
        img_width, img_height = img.size
        img.verify()
        # Re-open after verify (verify() closes the handle)
        img2 = PILImage.open(io.BytesIO(image_bytes))
        img_width, img_height = img2.size
    except UnidentifiedImageError:
        raise HTTPException(status_code=422, detail="File is not a valid image.")
    except Exception as exc:
        img_width, img_height = 0, 0

    # 4. Save to disk
    ext = MIME_TO_EXT.get(content_type, "jpg")
    filename = f"{uuid.uuid4()}.{ext}"
    file_path = get_upload_dir() / filename
    async with aiofiles.open(file_path, "wb") as f:
        await f.write(image_bytes)

    return f"/uploads/{filename}", img_width, img_height



def delete_image(image_url: Optional[str]) -> None:
    """Remove an image file from disk. Silently ignores missing files."""
    if not image_url:
        return
    # Strip leading /uploads/ prefix to get filename
    filename = image_url.lstrip("/").lstrip("uploads/")
    path = get_upload_dir() / Path(filename).name
    try:
        path.unlink(missing_ok=True)
    except Exception as exc:
        # Best-effort: log but don't raise
        import logging
        logging.getLogger(__name__).warning("Could not delete image %s: %s", path, exc)
