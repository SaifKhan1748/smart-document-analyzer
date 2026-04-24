"""
src/ingestion/ocr.py – OCR Handler

Provides a unified interface for extracting text from images using:
  1. EasyOCR  – primary (handles multilingual, no system dependency)
  2. Tesseract – fallback (faster, widely available)

Used by the PDF parser for:
  - Scanned / image-only PDFs
  - Pages with very little extractable text (< 50 chars)
  - Pages with FORCE_OCR=true

Usage:
    from src.ingestion.ocr import OCRHandler
    ocr = OCRHandler()
    text = ocr.extract_text("path/to/page_image.png")
"""

from __future__ import annotations

from pathlib import Path

from config import settings
from src.utils.helpers import normalize_text
from src.utils.logger import get_logger

logger = get_logger(__name__)


class OCRHandler:
    """
    Wrapper around EasyOCR and Tesseract for image-to-text extraction.

    Lazy-loads the OCR engine on first use to avoid slow startup times.
    Falls back gracefully: EasyOCR → Tesseract → empty string.
    """

    def __init__(self) -> None:
        self._easyocr_reader = None
        self._tesseract_available = self._check_tesseract()
        self._easyocr_available = self._check_easyocr()

        if self._easyocr_available:
            logger.info("OCRHandler: EasyOCR available (primary)")
        if self._tesseract_available:
            logger.info("OCRHandler: Tesseract available (fallback)")
        if not self._easyocr_available and not self._tesseract_available:
            logger.warning(
                "OCRHandler: Neither EasyOCR nor Tesseract found. "
                "OCR will not work. Install one: pip install easyocr  "
                "or  apt-get install tesseract-ocr"
            )

    # ── Public API ────────────────────────────────────────────────────────────

    def extract_text(self, image_path: str | Path, lang: str = "en") -> str:
        """
        Extract text from an image file.

        Args:
            image_path: Path to a PNG/JPEG image.
            lang:       Language code (default "en").

        Returns:
            Cleaned text string. Empty string if OCR is unavailable.
        """
        path = Path(image_path)
        if not path.exists():
            logger.error(f"OCR: image not found: {image_path}")
            return ""

        # Try EasyOCR first
        if self._easyocr_available:
            text = self._run_easyocr(path, lang)
            if text.strip():
                return normalize_text(text)

        # Fallback to Tesseract
        if self._tesseract_available:
            text = self._run_tesseract(path, lang)
            if text.strip():
                return normalize_text(text)

        logger.warning(f"OCR: could not extract text from {path.name}")
        return ""

    def extract_text_from_pil(self, pil_image, lang: str = "en") -> str:
        """Extract text from a PIL Image object (used when rendering PDF pages)."""
        import tempfile, os
        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
            pil_image.save(tmp.name)
            tmp_path = tmp.name
        try:
            return self.extract_text(tmp_path, lang)
        finally:
            os.unlink(tmp_path)

    # ── EasyOCR ───────────────────────────────────────────────────────────────

    def _check_easyocr(self) -> bool:
        try:
            import easyocr  # noqa: F401
            return True
        except ImportError:
            return False

    def _get_easyocr_reader(self, lang: str = "en"):
        """Lazy-load EasyOCR reader (downloads models on first use)."""
        if self._easyocr_reader is None:
            import easyocr
            lang_code = [lang] if lang != "en" else ["en"]
            logger.debug("Loading EasyOCR model (first run may take a moment)...")
            self._easyocr_reader = easyocr.Reader(
                lang_code,
                gpu=False,      # set True if you have CUDA
                verbose=False,
            )
        return self._easyocr_reader

    def _run_easyocr(self, path: Path, lang: str) -> str:
        """Run EasyOCR on an image file, return joined text."""
        try:
            reader = self._get_easyocr_reader(lang)
            results = reader.readtext(str(path), detail=0, paragraph=True)
            return "\n".join(results)
        except Exception as e:
            logger.warning(f"EasyOCR failed on {path.name}: {e}")
            return ""

    # ── Tesseract ─────────────────────────────────────────────────────────────

    def _check_tesseract(self) -> bool:
        try:
            import pytesseract
            pytesseract.pytesseract.tesseract_cmd = settings.TESSERACT_CMD
            pytesseract.get_tesseract_version()
            return True
        except Exception:
            return False

    def _run_tesseract(self, path: Path, lang: str) -> str:
        """Run Tesseract OCR on an image file."""
        try:
            import pytesseract
            from PIL import Image

            pytesseract.pytesseract.tesseract_cmd = settings.TESSERACT_CMD
            img = Image.open(str(path))

            # Pre-process: convert to grayscale for better accuracy
            img = img.convert("L")

            text = pytesseract.image_to_string(
                img,
                lang=lang,
                config="--oem 3 --psm 3",  # best accuracy settings
            )
            return text
        except Exception as e:
            logger.warning(f"Tesseract failed on {path.name}: {e}")
            return ""

    # ── Batch page OCR (for full document OCR) ───────────────────────────────

    def ocr_pdf_pages(
        self, pdf_path: str | Path, dpi: int = 200
    ) -> dict[int, str]:
        """
        Render every page of a PDF to an image and OCR it.
        Returns a dict mapping page_number (1-indexed) → extracted text.

        Useful as a last-resort for fully scanned PDFs.
        """
        import fitz  # PyMuPDF

        results: dict[int, str] = {}
        path = Path(pdf_path)

        try:
            doc = fitz.open(str(path))
            logger.info(f"Full-document OCR: {len(doc)} pages in '{path.name}'")

            for page_num in range(len(doc)):
                pg = doc[page_num]
                pix = pg.get_pixmap(dpi=dpi)

                # Save to temp file then OCR
                import tempfile, os
                with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
                    pix.save(tmp.name)
                    tmp_path = tmp.name

                text = self.extract_text(tmp_path)
                os.unlink(tmp_path)
                results[page_num + 1] = text
                logger.debug(f"OCR page {page_num + 1}/{len(doc)}: {len(text)} chars")

            doc.close()
        except Exception as e:
            logger.error(f"Full-document OCR failed: {e}")

        return results
