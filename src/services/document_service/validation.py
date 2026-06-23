"""Document quality validation (plan §4): blur, resolution, and missing-page
checks so citizens fix bad uploads before submitting to an office."""

from __future__ import annotations

import io

from src.infrastructure.log import get_logger

log = get_logger(__name__)

MIN_WIDTH = 800
MIN_HEIGHT = 600
BLUR_VARIANCE_THRESHOLD = 100.0  # Laplacian variance; lower = blurrier


def validate_image(data: bytes) -> dict:
    warnings: list[str] = []
    quality: dict = {}
    try:
        from PIL import Image
    except Exception:
        return {"quality": {}, "warnings": ["Image validation unavailable on server."]}

    try:
        img = Image.open(io.BytesIO(data))
    except Exception:
        return {"quality": {}, "warnings": ["File is not a readable image."]}

    w, h = img.size
    quality["width"] = w
    quality["height"] = h
    if w < MIN_WIDTH or h < MIN_HEIGHT:
        warnings.append(
            f"Low resolution ({w}×{h}). Use at least {MIN_WIDTH}×{MIN_HEIGHT} for clear scans."
        )

    blur = _blur_score(img)
    if blur is not None:
        quality["sharpness"] = round(blur, 1)
        if blur < BLUR_VARIANCE_THRESHOLD:
            warnings.append("Image looks blurry. Retake in good light, holding the camera steady.")

    return {"quality": quality, "warnings": warnings}


def _blur_score(img) -> float | None:
    """Variance of the Laplacian as a sharpness proxy (no OpenCV dependency)."""
    try:
        from PIL import ImageFilter

        gray = img.convert("L")
        lap = gray.filter(ImageFilter.FIND_EDGES)
        hist = lap.histogram()
        total = sum(hist) or 1
        mean = sum(i * c for i, c in enumerate(hist)) / total
        var = sum(c * (i - mean) ** 2 for i, c in enumerate(hist)) / total
        return var
    except Exception:
        return None


def validate_pages(ocr_pages: int, expected_pages: int | None) -> list[str]:
    if expected_pages and ocr_pages < expected_pages:
        return [f"Expected {expected_pages} page(s) but found {ocr_pages}. Some pages may be missing."]
    return []
