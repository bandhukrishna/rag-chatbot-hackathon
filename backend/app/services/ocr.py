"""OCR service.

Automatically detects scanned/image-only pages and runs OCR (tesseract via
pdf2image + pytesseract) only when the native text layer is too thin.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)

_PDF2IMAGE_OK = True
_PYTESSERACT_OK = True
try:
    from pdf2image import convert_from_bytes
except Exception:  # pragma: no cover
    _PDF2IMAGE_OK = False
try:
    import pytesseract
except Exception:  # pragma: no cover
    _PYTESSERACT_OK = False


@dataclass
class OcrResult:
    page_number: int
    text: str
    used_ocr: bool
    method: str


def ocr_available() -> bool:
    if not (settings.ocr_enabled and _PDF2IMAGE_OK and _PYTESSERACT_OK):
        return False
    return _executables_ok()


def _executables_ok() -> bool:
    # Ensure both binaries exist on PATH.
    from shutil import which

    return which("pdftoppm") is not None and which("tesseract") is not None


def needs_ocr(extracted_text: str) -> bool:
    """Heuristic: a page with very little extractable text is scanned."""
    if not settings.ocr_enabled:
        return False
    text = (extracted_text or "").strip()
    return len(text) < settings.ocr_min_text_chars


def ocr_page(pdf_bytes: bytes, page_index: int, dpi: int | None = None) -> str:
    """Render one page and run OCR. ``page_index`` is 0-based."""
    if not (ocr_available()):
        logger.warning("OCR unavailable; falling back to empty text")
        return ""

    dpi = dpi or settings.ocr_dpi
    try:
        images = convert_from_bytes(
            pdf_bytes,
            first_page=page_index + 1,
            last_page=page_index + 1,
            dpi=dpi,
            fmt="png",
        )
        if not images:
            return ""
        image = images[0]
        if hasattr(image, "mode") and image.mode not in ("L", "RGB"):
            image = image.convert("L")
        text = pytesseract.image_to_string(image, lang=settings.ocr_lang)
        return text or ""
    except Exception as exc:  # pragma: no cover
        logger.error("OCR failed for page %s: %s", page_index + 1, exc)
        return ""
