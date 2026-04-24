"""
src/ingestion/parser.py – PDF Parsing Pipeline

This is the main entry point for all PDF ingestion. It implements a
"waterfall" strategy:

  1. PRIMARY  → Unstructured.io  (hi-res layout-aware: handles columns, tables, images)
  2. FALLBACK → PyMuPDF + pdfplumber (fast, reliable for clean digital PDFs)
  3. OCR PATH → EasyOCR / Tesseract  (for scanned / image-only pages)

Every parsed page is returned as a `ParsedPage` dataclass containing:
  - raw text
  - structured elements (headings, paragraphs, tables, images)
  - metadata (source file, page number, detected section title, etc.)

Usage:
    from src.ingestion.parser import PDFParser
    parser = PDFParser()
    pages = parser.parse("path/to/file.pdf")
"""

from __future__ import annotations

import json
import os
import re
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from config import settings
from src.utils.helpers import compute_file_hash, normalize_text, remove_header_footer_patterns
from src.utils.logger import get_logger

logger = get_logger(__name__)


# ─────────────────────────────────────────────────────────────────────────────
#  Data Models
# ─────────────────────────────────────────────────────────────────────────────

@dataclass
class PageElement:
    """A single structural element extracted from a PDF page."""
    element_type: str          # paragraph | heading | table | image | list | footer
    content: str               # text content (tables as Markdown)
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class ParsedPage:
    """All content extracted from one PDF page."""
    page_number: int
    text: str                                  # full clean text of the page
    elements: list[PageElement] = field(default_factory=list)
    tables: list[str] = field(default_factory=list)   # tables as Markdown strings
    images: list[dict] = field(default_factory=list)  # image metadata dicts
    section_title: str = ""                    # nearest heading above this page
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class ParsedDocument:
    """Complete parsed representation of a PDF file."""
    file_path: str
    file_name: str
    file_hash: str
    total_pages: int
    pages: list[ParsedPage]
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def full_text(self) -> str:
        return "\n\n".join(p.text for p in self.pages if p.text.strip())

    @property
    def all_tables(self) -> list[str]:
        return [t for page in self.pages for t in page.tables]


# ─────────────────────────────────────────────────────────────────────────────
#  Parser Router
# ─────────────────────────────────────────────────────────────────────────────

class PDFParser:
    """
    Unified PDF parser that selects the best strategy per document.

    Priority order (configurable via settings.PDF_PARSER):
        unstructured → PyMuPDF fallback → OCR fallback
    """

    def __init__(self) -> None:
        self._parser_preference = settings.PDF_PARSER
        self._force_ocr = settings.FORCE_OCR
        logger.info(
            f"PDFParser initialised | preference={self._parser_preference} "
            f"| force_ocr={self._force_ocr}"
        )

    # ── Public API ────────────────────────────────────────────────────────────

    def parse(self, file_path: str | Path) -> ParsedDocument:
        """
        Parse a PDF file and return a structured ParsedDocument.

        Args:
            file_path: Path to the PDF file.

        Returns:
            ParsedDocument with all pages, elements, and metadata.
        """
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"PDF not found: {file_path}")
        if path.suffix.lower() != ".pdf":
            raise ValueError(f"Expected a .pdf file, got: {path.suffix}")

        logger.info(f"Parsing PDF: {path.name}")
        file_hash = compute_file_hash(path)

        # ── Try parsers in order ─────────────────────────────────────────────
        pages: list[ParsedPage] = []

        if self._parser_preference == "unstructured":
            pages = self._parse_with_unstructured(path)
            if not pages:
                logger.warning("Unstructured returned no content – falling back to PyMuPDF")
                pages = self._parse_with_pymupdf(path)

        elif self._parser_preference == "llamaparse":
            pages = self._parse_with_llamaparse(path)
            if not pages:
                pages = self._parse_with_pymupdf(path)

        else:  # pymupdf (explicit or fallback)
            pages = self._parse_with_pymupdf(path)

        # ── OCR pass for blank pages ─────────────────────────────────────────
        pages = self._ocr_blank_pages(path, pages)

        # ── Post-processing ──────────────────────────────────────────────────
        pages = self._post_process(pages)

        doc = ParsedDocument(
            file_path=str(path.resolve()),
            file_name=path.name,
            file_hash=file_hash,
            total_pages=len(pages),
            pages=pages,
            metadata={"parser_used": self._parser_preference},
        )
        logger.success(
            f"Parsed '{path.name}': {doc.total_pages} pages, "
            f"{len(doc.all_tables)} tables"
        )
        return doc

    # ── Strategy: Unstructured.io ─────────────────────────────────────────────

    def _parse_with_unstructured(self, path: Path) -> list[ParsedPage]:
        """
        Use Unstructured.io hi-res mode for layout-aware parsing.
        Handles multi-column, complex tables, headings, and mixed content.
        """
        try:
            from unstructured.partition.pdf import partition_pdf

            logger.debug("Using Unstructured.io hi-res parser")
            elements = partition_pdf(
                filename=str(path),
                strategy="hi_res",            # best quality, uses OCR if needed
                infer_table_structure=True,   # extract tables as HTML
                include_page_breaks=True,     # preserve page boundaries
                languages=["eng"],
            )

            return self._elements_to_pages(elements, path)

        except ImportError:
            logger.warning("unstructured not installed – skipping")
            return []
        except Exception as e:
            logger.warning(f"Unstructured failed: {e} – falling back")
            return []

    def _elements_to_pages(self, elements, path: Path) -> list[ParsedPage]:
        """Convert Unstructured element list to our ParsedPage format."""
        from unstructured.documents.elements import (
            PageBreak, Table, Title, Header, Footer,
            NarrativeText, ListItem, Image
        )

        pages_dict: dict[int, ParsedPage] = {}
        current_page = 1
        current_section = ""

        for el in elements:
            # Track page number
            if hasattr(el, "metadata") and hasattr(el.metadata, "page_number"):
                pg = el.metadata.page_number or current_page
            else:
                pg = current_page

            if isinstance(el, PageBreak):
                current_page += 1
                continue

            # Initialise page if first time seeing it
            if pg not in pages_dict:
                pages_dict[pg] = ParsedPage(
                    page_number=pg,
                    text="",
                    section_title=current_section,
                )

            page = pages_dict[pg]
            text_content = el.text.strip() if el.text else ""

            if isinstance(el, (Title, Header)):
                current_section = text_content
                page.section_title = current_section
                page.elements.append(PageElement("heading", text_content))
                page.text += f"\n## {text_content}\n"

            elif isinstance(el, Table):
                # Tables come with HTML; convert to Markdown
                md_table = self._html_table_to_markdown(
                    getattr(el.metadata, "text_as_html", text_content)
                )
                page.tables.append(md_table)
                page.elements.append(PageElement("table", md_table))
                page.text += f"\n{md_table}\n"

            elif isinstance(el, Image):
                img_meta = {"page": pg, "source": path.name}
                page.images.append(img_meta)
                page.elements.append(PageElement("image", "[IMAGE]", img_meta))

            elif isinstance(el, Footer):
                pass  # skip footers

            elif text_content:
                etype = "list" if isinstance(el, ListItem) else "paragraph"
                page.elements.append(PageElement(etype, text_content))
                page.text += f"\n{text_content}"

        return [pages_dict[k] for k in sorted(pages_dict)]

    # ── Strategy: PyMuPDF + pdfplumber ───────────────────────────────────────

    def _parse_with_pymupdf(self, path: Path) -> list[ParsedPage]:
        """
        Fast parsing with PyMuPDF (text + structure) and
        pdfplumber (table extraction).
        """
        try:
            import fitz  # PyMuPDF

            logger.debug("Using PyMuPDF parser")
            doc = fitz.open(str(path))
            table_map = self._extract_tables_pdfplumber(path)
            pages: list[ParsedPage] = []
            current_section = ""

            for page_num in range(len(doc)):
                fitz_page = doc[page_num]
                pg_no = page_num + 1  # 1-indexed

                # Extract text with layout preservation
                raw_text = fitz_page.get_text("text")
                blocks = fitz_page.get_text("dict")["blocks"]

                elements: list[PageElement] = []
                section_title = current_section

                # Detect headings by font size heuristic
                for block in blocks:
                    if block.get("type") != 0:  # 0 = text block
                        continue
                    for line in block.get("lines", []):
                        for span in line.get("spans", []):
                            text = span.get("text", "").strip()
                            size = span.get("size", 12)
                            flags = span.get("flags", 0)
                            is_bold = bool(flags & 2**4)

                            if not text:
                                continue

                            # Heading heuristic: large font OR bold + short line
                            if size >= 14 or (is_bold and len(text) < 80):
                                elements.append(PageElement("heading", text))
                                current_section = text
                                section_title = text
                            else:
                                elements.append(PageElement("paragraph", text))

                # Add tables from pdfplumber
                pg_tables = table_map.get(pg_no, [])
                page_text = normalize_text(raw_text)

                parsed_page = ParsedPage(
                    page_number=pg_no,
                    text=page_text,
                    elements=elements,
                    tables=pg_tables,
                    section_title=section_title,
                )
                pages.append(parsed_page)

            doc.close()
            return pages

        except ImportError:
            logger.error("PyMuPDF (fitz) not installed – cannot parse PDF")
            raise
        except Exception as e:
            logger.error(f"PyMuPDF parsing failed: {e}")
            raise

    def _extract_tables_pdfplumber(self, path: Path) -> dict[int, list[str]]:
        """Extract tables from all pages using pdfplumber. Returns {page_no: [md_table]}."""
        tables: dict[int, list[str]] = {}
        try:
            import pdfplumber

            with pdfplumber.open(str(path)) as pdf:
                for pg_no, page in enumerate(pdf.pages, start=1):
                    raw_tables = page.extract_tables()
                    if raw_tables:
                        tables[pg_no] = [
                            self._list_table_to_markdown(t) for t in raw_tables
                        ]
        except Exception as e:
            logger.warning(f"pdfplumber table extraction failed: {e}")
        return tables

    # ── Strategy: LlamaParse (cloud) ─────────────────────────────────────────

    def _parse_with_llamaparse(self, path: Path) -> list[ParsedPage]:
        """Use LlamaParse (LlamaCloud) for premium cloud-based parsing."""
        if not settings.LLAMA_CLOUD_API_KEY:
            logger.warning("LLAMA_CLOUD_API_KEY not set – skipping LlamaParse")
            return []
        try:
            from llama_parse import LlamaParse

            logger.debug("Using LlamaParse cloud parser")
            parser = LlamaParse(
                api_key=settings.LLAMA_CLOUD_API_KEY,
                result_type="markdown",
                verbose=False,
            )
            documents = parser.load_data(str(path))
            # LlamaParse returns LlamaIndex Documents; convert to ParsedPages
            pages = []
            for i, doc in enumerate(documents):
                pg = ParsedPage(
                    page_number=i + 1,
                    text=normalize_text(doc.text),
                )
                pages.append(pg)
            return pages
        except Exception as e:
            logger.warning(f"LlamaParse failed: {e}")
            return []

    # ── OCR for blank pages ───────────────────────────────────────────────────

    def _ocr_blank_pages(
        self, path: Path, pages: list[ParsedPage]
    ) -> list[ParsedPage]:
        """
        For any page with very little text (< 50 chars) or if FORCE_OCR is set,
        run OCR via the OCRHandler to recover text from scanned images.
        """
        try:
            from src.ingestion.ocr import OCRHandler
            ocr = OCRHandler()
        except Exception as e:
            logger.warning(f"OCR handler unavailable: {e}")
            return pages

        import fitz

        try:
            doc = fitz.open(str(path))
        except Exception:
            return pages

        updated = []
        for page in pages:
            needs_ocr = self._force_ocr or len(page.text.strip()) < 50
            if needs_ocr:
                try:
                    fitz_page = doc[page.page_number - 1]
                    # Render page to image
                    pix = fitz_page.get_pixmap(dpi=200)
                    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
                        pix.save(tmp.name)
                        img_path = tmp.name
                    ocr_text = ocr.extract_text(img_path)
                    os.unlink(img_path)
                    if ocr_text.strip():
                        page.text = normalize_text(ocr_text)
                        page.metadata["ocr"] = True
                        logger.debug(f"OCR applied to page {page.page_number}")
                except Exception as e:
                    logger.warning(f"OCR failed on page {page.page_number}: {e}")
            updated.append(page)

        doc.close()
        return updated

    # ── Post-processing ───────────────────────────────────────────────────────

    def _post_process(self, pages: list[ParsedPage]) -> list[ParsedPage]:
        """
        Apply text cleaning to all pages:
          - Remove header/footer patterns (page numbers, running headers)
          - Normalise unicode and whitespace
          - Propagate section titles forward
        """
        last_section = ""
        for page in pages:
            page.text = remove_header_footer_patterns(page.text)
            page.text = normalize_text(page.text)
            if not page.section_title and last_section:
                page.section_title = last_section
            if page.section_title:
                last_section = page.section_title
        return pages

    # ── Table conversion utilities ────────────────────────────────────────────

    def _html_table_to_markdown(self, html: str) -> str:
        """Convert an HTML table string to a Markdown table."""
        if not html:
            return ""
        try:
            import re as _re
            rows = _re.findall(r"<tr[^>]*>(.*?)</tr>", html, _re.DOTALL | _re.IGNORECASE)
            md_rows = []
            for i, row in enumerate(rows):
                cells = _re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", row, _re.DOTALL | _re.IGNORECASE)
                cells_clean = [_re.sub(r"<[^>]+>", "", c).strip() for c in cells]
                md_rows.append("| " + " | ".join(cells_clean) + " |")
                if i == 0:  # header separator
                    md_rows.append("| " + " | ".join(["---"] * len(cells_clean)) + " |")
            return "\n".join(md_rows)
        except Exception:
            return html  # return raw if conversion fails

    def _list_table_to_markdown(self, table: list[list]) -> str:
        """Convert a pdfplumber table (list of rows) to Markdown."""
        if not table:
            return ""
        rows = []
        for i, row in enumerate(table):
            cells = [str(c or "").strip() for c in row]
            rows.append("| " + " | ".join(cells) + " |")
            if i == 0:
                rows.append("| " + " | ".join(["---"] * len(cells)) + " |")
        return "\n".join(rows)
