"""OCR via Tesseract (plan §2, §4). Supports images and PDFs (Sinhala/Tamil/
English language packs). Degrades gracefully when Tesseract isn't installed."""

from __future__ import annotations

import io
from dataclasses import dataclass

from src.infrastructure.log import get_logger

log = get_logger(__name__)

# Tesseract language codes: English + Sinhala + Tamil.
OCR_LANGS = "eng+sin+tam"

# Cap PDF rendering so a maliciously large PDF can't exhaust memory/CPU.
_MAX_PDF_PAGES = 20


@dataclass
class OcrResult:
    text: str
    pages: int
    engine: str  # tesseract | unavailable


def _image_to_text(image) -> str:
    try:
        import pytesseract

        return pytesseract.image_to_string(image, lang=OCR_LANGS)
    except Exception:
        try:
            import pytesseract

            return pytesseract.image_to_string(image)  # fall back to default lang
        except Exception as exc:
            log.warning(f"Tesseract unavailable: {exc}")
            return ""


def ocr_bytes(data: bytes, content_type: str = "") -> OcrResult:
    is_pdf = content_type == "application/pdf" or data[:5] == b"%PDF-"
    try:
        from PIL import Image
    except Exception as exc:  # pragma: no cover
        log.warning(f"Pillow unavailable: {exc}")
        return OcrResult(text="", pages=0, engine="unavailable")

    if is_pdf:
        try:
            from pdf2image import convert_from_bytes

            # Render at most _MAX_PDF_PAGES pages (DoS guard).
            images = convert_from_bytes(data, last_page=_MAX_PDF_PAGES)
        except Exception as exc:
            log.warning(f"pdf2image unavailable: {exc}")
            return OcrResult(text="", pages=0, engine="unavailable")
        texts = [_image_to_text(img) for img in images]
        engine = "tesseract" if any(texts) else "unavailable"
        return OcrResult(text="\n\n".join(texts), pages=len(images), engine=engine)

    try:
        image = Image.open(io.BytesIO(data))
    except Exception as exc:
        log.warning(f"Cannot open image: {exc}")
        return OcrResult(text="", pages=0, engine="unavailable")
    text = _image_to_text(image)
    return OcrResult(text=text, pages=1, engine="tesseract" if text else "unavailable")
