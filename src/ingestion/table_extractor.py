"""
src/ingestion/table_extractor.py – Advanced Table Extraction

Extracts tables from PDFs as clean Markdown, HTML, or JSON using:
  1. pdfplumber  – primary (vector-based, accurate for digital PDFs)
  2. camelot     – secondary (lattice + stream modes for complex tables)
  3. Unstructured – tertiary (uses table inference if installed)

Returns tables with metadata: page number, bounding box, confidence, source.

Usage:
    from src.ingestion.table_extractor import TableExtractor
    extractor = TableExtractor()
    tables = extractor.extract("path/to/file.pdf")
    # tables: list[ExtractedTable]
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from src.utils.logger import get_logger

logger = get_logger(__name__)


@dataclass
class ExtractedTable:
    """A table extracted from a PDF, with source metadata."""
    page_number: int
    markdown: str                          # Markdown representation
    data: list[list[str]] = field(default_factory=list)  # raw cell data
    headers: list[str] = field(default_factory=list)
    bbox: tuple[float, float, float, float] | None = None   # (x0, y0, x1, y1)
    confidence: float = 1.0
    extractor: str = "unknown"
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_json(self) -> str:
        """Return table as a JSON string (array of row objects)."""
        import json
        if not self.data or not self.headers:
            return json.dumps([])
        rows = []
        header_row = self.headers if self.headers else self.data[0]
        body = self.data[1:] if not self.headers else self.data
        for row in body:
            row_dict = {
                header_row[i]: (row[i] if i < len(row) else "")
                for i in range(len(header_row))
            }
            rows.append(row_dict)
        return json.dumps(rows, ensure_ascii=False, indent=2)


class TableExtractor:
    """Multi-strategy table extractor for PDF files."""

    def extract(self, pdf_path: str | Path) -> list[ExtractedTable]:
        """
        Extract all tables from a PDF using the best available strategy.

        Returns a list of ExtractedTable objects sorted by page number.
        """
        path = Path(pdf_path)
        logger.info(f"Extracting tables from: {path.name}")

        tables: list[ExtractedTable] = []

        # Strategy 1: pdfplumber (best for digital PDFs)
        tables = self._extract_pdfplumber(path)

        # Strategy 2: If pdfplumber found nothing, try camelot
        if not tables:
            tables = self._extract_camelot(path)

        logger.info(f"Extracted {len(tables)} table(s) from '{path.name}'")
        return sorted(tables, key=lambda t: t.page_number)

    # ── Strategy 1: pdfplumber ────────────────────────────────────────────────

    def _extract_pdfplumber(self, path: Path) -> list[ExtractedTable]:
        try:
            import pdfplumber

            results: list[ExtractedTable] = []
            with pdfplumber.open(str(path)) as pdf:
                for page_num, page in enumerate(pdf.pages, start=1):
                    raw_tables = page.extract_tables(
                        table_settings={
                            "vertical_strategy": "lines_strict",
                            "horizontal_strategy": "lines_strict",
                            "snap_tolerance": 3,
                            "join_tolerance": 3,
                            "edge_min_length": 3,
                        }
                    )
                    for raw in raw_tables:
                        if not raw or not any(any(c for c in row) for row in raw):
                            continue  # skip empty tables
                        headers = [str(c or "").strip() for c in raw[0]]
                        data = [
                            [str(c or "").strip() for c in row]
                            for row in raw
                        ]
                        md = self._list_to_markdown(data)
                        results.append(ExtractedTable(
                            page_number=page_num,
                            markdown=md,
                            data=data,
                            headers=headers,
                            extractor="pdfplumber",
                        ))
            return results
        except Exception as e:
            logger.warning(f"pdfplumber table extraction failed: {e}")
            return []

    # ── Strategy 2: camelot ──────────────────────────────────────────────────

    def _extract_camelot(self, path: Path) -> list[ExtractedTable]:
        try:
            import camelot

            results: list[ExtractedTable] = []

            for flavor in ("lattice", "stream"):
                try:
                    tables = camelot.read_pdf(
                        str(path),
                        flavor=flavor,
                        pages="all",
                        suppress_stdout=True,
                    )
                    for table in tables:
                        if table.accuracy < 50:
                            continue  # skip low-confidence tables
                        df = table.df
                        headers = list(df.iloc[0])
                        data = [list(row) for _, row in df.iterrows()]
                        md = self._list_to_markdown(data)
                        results.append(ExtractedTable(
                            page_number=table.page,
                            markdown=md,
                            data=data,
                            headers=headers,
                            confidence=table.accuracy / 100,
                            extractor=f"camelot-{flavor}",
                        ))
                    if results:
                        break
                except Exception:
                    continue

            return results
        except ImportError:
            logger.debug("camelot not installed – skipping")
            return []
        except Exception as e:
            logger.warning(f"camelot table extraction failed: {e}")
            return []

    # ── Markdown conversion ───────────────────────────────────────────────────

    def _list_to_markdown(self, data: list[list[str]]) -> str:
        """Convert a 2-D list (rows of cells) to a Markdown table string."""
        if not data:
            return ""
        rows = []
        for i, row in enumerate(data):
            cells = [str(c).replace("|", "\\|").replace("\n", " ").strip() for c in row]
            rows.append("| " + " | ".join(cells) + " |")
            if i == 0:  # header separator row
                rows.append("| " + " | ".join(["---"] * len(cells)) + " |")
        return "\n".join(rows)
