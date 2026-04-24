"""
src/ingestion/document_processor.py – Document Processing Orchestrator

High-level class that ties together:
  1. PDF Parsing   (parser.py)
  2. Table Extraction (table_extractor.py)
  3. OCR (ocr.py)
  4. Caching of processed results to disk (avoids re-parsing on restart)

This is the main entry point called by the Streamlit UI and the
indexing pipeline. Returns a ParsedDocument ready for chunking.

Usage:
    from src.ingestion.document_processor import DocumentProcessor
    processor = DocumentProcessor()
    doc = processor.process("uploads/my_file.pdf")
"""

from __future__ import annotations

import json
import pickle
from pathlib import Path

from config import settings
from src.ingestion.parser import PDFParser, ParsedDocument
from src.ingestion.table_extractor import TableExtractor
from src.utils.helpers import compute_file_hash, safe_mkdir
from src.utils.logger import get_logger

logger = get_logger(__name__)

_CACHE_VERSION = "v1"  # bump this to invalidate all caches


class DocumentProcessor:
    """
    Orchestrates the full PDF ingestion pipeline with disk caching.

    On first call for a given file, runs parsing + table extraction
    and saves the result as a pickle in PROCESSED_DIR. Subsequent
    calls for the same file (identified by SHA-256 hash) return the
    cached result instantly.
    """

    def __init__(self) -> None:
        self._parser = PDFParser()
        self._table_extractor = TableExtractor()
        self._cache_dir = safe_mkdir(settings.PROCESSED_DIR)

    # ── Public API ────────────────────────────────────────────────────────────

    def process(self, pdf_path: str | Path, force_reprocess: bool = False) -> ParsedDocument:
        """
        Parse and enrich a PDF file.

        Args:
            pdf_path:        Path to the PDF.
            force_reprocess: If True, ignore any cached result.

        Returns:
            ParsedDocument with text, tables, elements, and metadata.
        """
        path = Path(pdf_path)
        file_hash = compute_file_hash(path)
        cache_path = self._cache_path(file_hash)

        # ── Cache hit ─────────────────────────────────────────────────────────
        if not force_reprocess and cache_path.exists():
            logger.info(f"Cache hit for '{path.name}' – loading from disk")
            return self._load_cache(cache_path)

        # ── Full pipeline ─────────────────────────────────────────────────────
        logger.info(f"Processing '{path.name}' (hash: {file_hash[:12]}…)")

        # Step 1: Parse PDF
        doc = self._parser.parse(path)

        # Step 2: Enrich with advanced table extraction
        self._enrich_tables(doc, path)

        # Step 3: Build document-level summary metadata
        doc.metadata.update(self._build_metadata(doc))

        # Step 4: Cache result
        self._save_cache(doc, cache_path)

        logger.success(f"Processing complete: '{path.name}'")
        return doc

    def process_batch(
        self,
        pdf_paths: list[str | Path],
        force_reprocess: bool = False,
    ) -> list[ParsedDocument]:
        """Process multiple PDFs and return a list of ParsedDocuments."""
        results = []
        for i, path in enumerate(pdf_paths, 1):
            logger.info(f"Batch processing [{i}/{len(pdf_paths)}]: {Path(path).name}")
            try:
                doc = self.process(path, force_reprocess=force_reprocess)
                results.append(doc)
            except Exception as e:
                logger.error(f"Failed to process '{path}': {e}")
        return results

    def get_processing_status(self, pdf_path: str | Path) -> dict:
        """Return the processing status for a file (cached or unprocessed)."""
        path = Path(pdf_path)
        file_hash = compute_file_hash(path)
        cache_path = self._cache_path(file_hash)
        return {
            "file": path.name,
            "hash": file_hash[:12],
            "cached": cache_path.exists(),
            "cache_path": str(cache_path),
        }

    def clear_cache(self, pdf_path: str | Path | None = None) -> None:
        """Clear cache for a specific file or all cached files."""
        if pdf_path:
            path = Path(pdf_path)
            file_hash = compute_file_hash(path)
            cache_path = self._cache_path(file_hash)
            if cache_path.exists():
                cache_path.unlink()
                logger.info(f"Cache cleared for '{path.name}'")
        else:
            for f in self._cache_dir.glob("*.pkl"):
                f.unlink()
            logger.info("All processing caches cleared")

    # ── Private helpers ───────────────────────────────────────────────────────

    def _enrich_tables(self, doc: ParsedDocument, path: Path) -> None:
        """
        Run the dedicated table extractor and merge results into the
        ParsedDocument's pages (adds any tables missed by the primary parser).
        """
        try:
            extracted = self._table_extractor.extract(path)
            existing_per_page: dict[int, set] = {}
            for page in doc.pages:
                existing_per_page[page.page_number] = set(page.tables)

            added = 0
            for table in extracted:
                pg_no = table.page_number
                if pg_no <= len(doc.pages):
                    page = doc.pages[pg_no - 1]
                    if table.markdown not in existing_per_page.get(pg_no, set()):
                        page.tables.append(table.markdown)
                        added += 1

            if added:
                logger.debug(f"Table enrichment added {added} table(s)")
        except Exception as e:
            logger.warning(f"Table enrichment failed: {e}")

    def _build_metadata(self, doc: ParsedDocument) -> dict:
        """Compute aggregate metadata for a document."""
        total_chars = sum(len(p.text) for p in doc.pages)
        total_tables = sum(len(p.tables) for p in doc.pages)
        total_images = sum(len(p.images) for p in doc.pages)

        # Extract all unique section titles
        sections = list(dict.fromkeys(
            p.section_title for p in doc.pages if p.section_title
        ))

        return {
            "total_characters": total_chars,
            "total_tables": total_tables,
            "total_images": total_images,
            "sections": sections,
            "avg_chars_per_page": total_chars // max(doc.total_pages, 1),
        }

    def _cache_path(self, file_hash: str) -> Path:
        return self._cache_dir / f"{_CACHE_VERSION}_{file_hash}.pkl"

    def _save_cache(self, doc: ParsedDocument, cache_path: Path) -> None:
        try:
            with open(cache_path, "wb") as f:
                pickle.dump(doc, f, protocol=pickle.HIGHEST_PROTOCOL)
            logger.debug(f"Cached processed document to {cache_path.name}")
        except Exception as e:
            logger.warning(f"Could not cache document: {e}")

    def _load_cache(self, cache_path: Path) -> ParsedDocument:
        with open(cache_path, "rb") as f:
            return pickle.load(f)
