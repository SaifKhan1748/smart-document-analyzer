"""
src/chunking/chunker.py – Smart Chunking Pipeline (Step 3)

Implements a two-pass hierarchical + semantic chunking strategy:

  Pass 1 – Structural split:
    • RecursiveCharacterTextSplitter respects natural boundaries
      (paragraphs → sentences → words).
    • Tables and headings are kept as atomic chunks (never split).
    • Dynamic chunk size per content type:
        - paragraph → CHUNK_SIZE (default 1000)
        - table     → 2× CHUNK_SIZE (tables can be long)
        - heading   → kept whole (≤ 200 chars)

  Pass 2 – Semantic refinement (optional, requires sentence-transformers):
    • Adjacent small chunks from the same section are merged if their
      embedding cosine similarity is above a threshold.
    • This keeps topically coherent sentences together without
      exceeding the maximum token window.

  Every returned chunk (LangChain Document) carries rich metadata:
    - source        : original PDF filename
    - file_hash     : SHA-256 of the source PDF
    - page_number   : page(s) the chunk came from
    - section_title : nearest section heading
    - chunk_type    : "text" | "table" | "heading"
    - chunk_index   : sequential index within the document
    - char_count    : character length of the chunk
    - word_count    : word count

Usage:
    from src.chunking.chunker import SmartChunker
    chunker = SmartChunker()
    chunks = chunker.chunk(parsed_doc)   # list[Document]
"""

from __future__ import annotations

from typing import Any

from langchain_core.documents import Document

from config import settings
from src.ingestion.parser import ParsedDocument, ParsedPage
from src.utils.logger import get_logger

logger = get_logger(__name__)


# ─────────────────────────────────────────────────────────────────────────────
#  SmartChunker
# ─────────────────────────────────────────────────────────────────────────────

class SmartChunker:
    """
    Two-pass hierarchical + semantic chunker.

    Pass 1: structural splitting with RecursiveCharacterTextSplitter.
    Pass 2: optional semantic merging of adjacent small chunks.
    """

    # Content-type-specific sizes
    _TYPE_CHUNK_SIZE: dict[str, int] = {}

    def __init__(self) -> None:
        base = settings.CHUNK_SIZE
        self._TYPE_CHUNK_SIZE = {
            "text":    base,
            "table":   base * 2,   # tables tend to be longer
            "heading": 200,        # headings are short; keep whole
        }
        self._overlap = settings.CHUNK_OVERLAP
        self._use_semantic = settings.SEMANTIC_CHUNKING
        self._splitter_cache: dict[int, Any] = {}  # size → splitter
        logger.info(
            f"SmartChunker | base_size={base} overlap={self._overlap} "
            f"semantic={self._use_semantic}"
        )

    # ── Public API ─────────────────────────────────────────────────────────────

    def chunk(self, doc: ParsedDocument) -> list[Document]:
        """
        Chunk a ParsedDocument into LangChain Documents with rich metadata.

        Args:
            doc: ParsedDocument from the ingestion pipeline.

        Returns:
            List of LangChain Document objects ready for embedding.
        """
        logger.info(f"Chunking '{doc.file_name}' ({doc.total_pages} pages)")
        raw_chunks: list[Document] = []

        for page in doc.pages:
            raw_chunks.extend(self._chunk_page(page, doc))

        # Pass 2 – semantic merging
        if self._use_semantic and len(raw_chunks) > 1:
            raw_chunks = self._semantic_merge(raw_chunks)

        # Final: assign sequential index and word_count
        final: list[Document] = []
        for idx, chunk in enumerate(raw_chunks):
            chunk.metadata["chunk_index"] = idx
            chunk.metadata["word_count"] = len(chunk.page_content.split())
            chunk.metadata["char_count"] = len(chunk.page_content)
            final.append(chunk)

        logger.success(
            f"Chunked '{doc.file_name}' into {len(final)} chunks "
            f"(avg {sum(c.metadata['char_count'] for c in final) // max(len(final), 1)} chars)"
        )
        return final

    def chunk_batch(self, docs: list[ParsedDocument]) -> list[Document]:
        """Chunk multiple documents and return a flat list."""
        all_chunks: list[Document] = []
        for doc in docs:
            all_chunks.extend(self.chunk(doc))
        return all_chunks

    # ── Pass 1: Structural chunking ────────────────────────────────────────────

    def _chunk_page(
        self, page: ParsedPage, doc: ParsedDocument
    ) -> list[Document]:
        """Produce structural chunks for a single page."""
        chunks: list[Document] = []
        base_meta = {
            "source":       doc.file_name,
            "file_hash":    doc.file_hash,
            "page_number":  page.page_number,
            "section_title": page.section_title,
        }

        # ── Tables → single atomic chunks (never split) ──────────────────────
        for table_md in page.tables:
            if not table_md.strip():
                continue
            # If table exceeds max size, split on rows
            table_chunks = self._split_table(table_md, base_meta)
            chunks.extend(table_chunks)

        # ── Headings → individual chunks ─────────────────────────────────────
        for el in page.elements:
            if el.element_type == "heading" and el.content.strip():
                meta = {**base_meta, "chunk_type": "heading"}
                chunks.append(Document(page_content=el.content.strip(), metadata=meta))

        # ── Main text → recursive splitter ───────────────────────────────────
        text = page.text.strip()
        if text:
            # Remove table content that's already captured separately
            text = self._remove_table_text(text, page.tables)
            if text.strip():
                text_chunks = self._split_text(text, base_meta)
                chunks.extend(text_chunks)

        return chunks

    def _split_text(self, text: str, base_meta: dict) -> list[Document]:
        """Recursively split text and attach metadata."""
        splitter = self._get_splitter(self._TYPE_CHUNK_SIZE["text"])
        parts = splitter.split_text(text)
        docs = []
        for part in parts:
            if part.strip():
                meta = {**base_meta, "chunk_type": "text"}
                docs.append(Document(page_content=part.strip(), metadata=meta))
        return docs

    def _split_table(self, table_md: str, base_meta: dict) -> list[Document]:
        """
        Keep tables as single chunks where possible.
        If a table is > 2×CHUNK_SIZE, split it by rows while preserving the header.
        """
        max_size = self._TYPE_CHUNK_SIZE["table"]
        meta = {**base_meta, "chunk_type": "table"}

        if len(table_md) <= max_size:
            return [Document(page_content=table_md, metadata=meta)]

        # Split large table: extract header row and distribute body rows
        lines = table_md.split("\n")
        header_lines = lines[:2] if len(lines) >= 2 else lines  # header + separator
        body_lines = lines[2:]

        chunks = []
        current_body: list[str] = []
        current_size = sum(len(l) for l in header_lines)

        for line in body_lines:
            if current_size + len(line) > max_size and current_body:
                content = "\n".join(header_lines + current_body)
                chunks.append(Document(page_content=content, metadata=meta))
                current_body = []
                current_size = sum(len(l) for l in header_lines)
            current_body.append(line)
            current_size += len(line)

        if current_body:
            content = "\n".join(header_lines + current_body)
            chunks.append(Document(page_content=content, metadata=meta))

        return chunks

    def _get_splitter(self, chunk_size: int):
        """Return (cached) RecursiveCharacterTextSplitter for a given size."""
        if chunk_size not in self._splitter_cache:
            from langchain_text_splitters import RecursiveCharacterTextSplitter
            self._splitter_cache[chunk_size] = RecursiveCharacterTextSplitter(
                chunk_size=chunk_size,
                chunk_overlap=self._overlap,
                # Ordered separators: prefer splitting on paragraph > sentence > word
                separators=["\n\n", "\n", ". ", "! ", "? ", "; ", ", ", " ", ""],
                length_function=len,
                is_separator_regex=False,
            )
        return self._splitter_cache[chunk_size]

    def _remove_table_text(self, text: str, tables: list[str]) -> str:
        """Remove table markdown from page text to avoid duplication."""
        for table in tables:
            if not table:
                continue
            # Try to remove exact match; tables may appear slightly different
            text = text.replace(table, "")
        return text

    # ── Pass 2: Semantic merging ───────────────────────────────────────────────

    def _semantic_merge(self, chunks: list[Document]) -> list[Document]:
        """
        Merge adjacent text chunks from the same page/section when their
        embeddings are highly similar, up to a combined size limit.

        Tables and headings are never merged.
        """
        try:
            from sentence_transformers import SentenceTransformer
            import numpy as np

            logger.debug("Running semantic merge pass...")
            model = SentenceTransformer(settings.EMBEDDING_MODEL, device="cpu")
            texts = [c.page_content for c in chunks]
            embeddings = model.encode(texts, batch_size=64, show_progress_bar=False)

            merged: list[Document] = []
            i = 0
            merge_threshold = 0.85   # cosine similarity above which we merge
            max_merge_size = int(settings.CHUNK_SIZE * 1.5)

            while i < len(chunks):
                current = chunks[i]
                # Only merge plain text chunks; leave tables/headings alone
                if current.metadata.get("chunk_type") != "text":
                    merged.append(current)
                    i += 1
                    continue

                # Greedily merge with next chunk if similar enough
                j = i + 1
                combined_text = current.page_content
                combined_meta = dict(current.metadata)

                while j < len(chunks):
                    next_chunk = chunks[j]
                    if next_chunk.metadata.get("chunk_type") != "text":
                        break
                    if next_chunk.metadata.get("page_number") != combined_meta.get("page_number"):
                        break  # don't merge across pages
                    if len(combined_text) + len(next_chunk.page_content) > max_merge_size:
                        break

                    # Cosine similarity check
                    sim = float(
                        np.dot(embeddings[i], embeddings[j])
                        / (np.linalg.norm(embeddings[i]) * np.linalg.norm(embeddings[j]) + 1e-10)
                    )
                    if sim < merge_threshold:
                        break

                    combined_text = combined_text + "\n\n" + next_chunk.page_content
                    j += 1

                merged.append(Document(
                    page_content=combined_text,
                    metadata=combined_meta,
                ))
                i = j

            logger.debug(
                f"Semantic merge: {len(chunks)} → {len(merged)} chunks "
                f"({len(chunks) - len(merged)} merged)"
            )
            return merged

        except ImportError:
            logger.warning("sentence-transformers not available; skipping semantic merge")
            return chunks
        except Exception as e:
            logger.warning(f"Semantic merge failed: {e}; returning structural chunks")
            return chunks
