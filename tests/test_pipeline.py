"""
tests/test_pipeline.py – Integration tests for the full RAG pipeline.

Run: pytest tests/ -v
"""

from __future__ import annotations

import io
import sys
from pathlib import Path

import pytest

# Ensure project root is on sys.path
sys.path.insert(0, str(Path(__file__).parent.parent))


# ─────────────────────────────────────────────────────────────────────────────
#  Config tests
# ─────────────────────────────────────────────────────────────────────────────

class TestConfig:
    def test_settings_load(self):
        from config import settings
        assert settings.APP_TITLE == "Smart Document Analyzer"
        assert settings.CHUNK_SIZE > 0
        assert settings.CHUNK_OVERLAP < settings.CHUNK_SIZE

    def test_dirs_created(self):
        from config import settings
        assert Path(settings.DATA_DIR).exists()
        assert Path(settings.UPLOAD_DIR).exists()


# ─────────────────────────────────────────────────────────────────────────────
#  Utility tests
# ─────────────────────────────────────────────────────────────────────────────

class TestHelpers:
    def test_normalize_text(self):
        from src.utils.helpers import normalize_text
        text = "Hello\u00a0World\u200b  \n\n\n\nSecond paragraph."
        result = normalize_text(text)
        assert "  " not in result
        assert result.count("\n\n") <= 1

    def test_truncate(self):
        from src.utils.helpers import truncate_text
        long = "a" * 1000
        assert len(truncate_text(long, 100)) <= 101  # +1 for ellipsis

    def test_batched(self):
        from src.utils.helpers import batched
        items = list(range(10))
        batches = list(batched(items, 3))
        assert len(batches) == 4
        assert batches[0] == [0, 1, 2]
        assert batches[-1] == [9]

    def test_compute_file_hash(self, tmp_path):
        from src.utils.helpers import compute_file_hash
        f = tmp_path / "test.txt"
        f.write_text("hello world")
        h1 = compute_file_hash(f)
        h2 = compute_file_hash(f)
        assert h1 == h2
        assert len(h1) == 64  # SHA-256 hex digest


# ─────────────────────────────────────────────────────────────────────────────
#  Chunker tests (no PDF needed)
# ─────────────────────────────────────────────────────────────────────────────

class TestChunker:
    def _make_doc(self):
        """Build a minimal ParsedDocument fixture."""
        from src.ingestion.parser import ParsedDocument, ParsedPage, PageElement
        page = ParsedPage(
            page_number=1,
            text="Introduction\n\nThis is the first paragraph of the document. "
                 "It contains important information about the methodology used. "
                 "The study involved 200 participants.\n\n"
                 "Results\n\nThe results showed a significant improvement (p < 0.05). "
                 "The effect size was large (Cohen's d = 0.8).",
            elements=[
                PageElement("heading", "Introduction"),
                PageElement("paragraph", "This is the first paragraph."),
                PageElement("heading", "Results"),
            ],
            tables=["| Metric | Value |\n|---|---|\n| Accuracy | 95% |"],
            section_title="Introduction",
        )
        return ParsedDocument(
            file_path="/tmp/test.pdf",
            file_name="test.pdf",
            file_hash="abc123",
            total_pages=1,
            pages=[page],
        )

    def test_chunk_returns_documents(self):
        from config import settings
        settings.SEMANTIC_CHUNKING = False  # skip slow semantic pass in tests
        from src.chunking.chunker import SmartChunker
        chunker = SmartChunker()
        doc = self._make_doc()
        chunks = chunker.chunk(doc)
        assert len(chunks) > 0

    def test_chunk_metadata(self):
        from config import settings
        settings.SEMANTIC_CHUNKING = False
        from src.chunking.chunker import SmartChunker
        chunker = SmartChunker()
        doc = self._make_doc()
        chunks = chunker.chunk(doc)
        for chunk in chunks:
            assert "source" in chunk.metadata
            assert "page_number" in chunk.metadata
            assert "chunk_type" in chunk.metadata
            assert chunk.metadata["source"] == "test.pdf"

    def test_table_chunk_type(self):
        from config import settings
        settings.SEMANTIC_CHUNKING = False
        from src.chunking.chunker import SmartChunker
        chunker = SmartChunker()
        doc = self._make_doc()
        chunks = chunker.chunk(doc)
        table_chunks = [c for c in chunks if c.metadata.get("chunk_type") == "table"]
        assert len(table_chunks) >= 1
        assert "Accuracy" in table_chunks[0].page_content


# ─────────────────────────────────────────────────────────────────────────────
#  Embedding tests
# ─────────────────────────────────────────────────────────────────────────────

class TestEmbeddings:
    @pytest.mark.skipif(
        not _try_import("sentence_transformers"),
        reason="sentence-transformers not installed"
    )
    def test_embed_query(self):
        from src.embeddings.embedder import HuggingFaceEmbeddingModel
        model = HuggingFaceEmbeddingModel()
        vec = model.embed_query("hello world")
        assert isinstance(vec, list)
        assert len(vec) > 0
        assert all(isinstance(v, float) for v in vec)

    @pytest.mark.skipif(
        not _try_import("sentence_transformers"),
        reason="sentence-transformers not installed"
    )
    def test_embed_documents_batch(self):
        from src.embeddings.embedder import HuggingFaceEmbeddingModel
        model = HuggingFaceEmbeddingModel()
        texts = ["sentence one", "sentence two", "sentence three"]
        vecs = model.embed_documents(texts)
        assert len(vecs) == 3
        assert len(vecs[0]) == len(vecs[1])  # same dimensionality


# ─────────────────────────────────────────────────────────────────────────────
#  Helpers
# ─────────────────────────────────────────────────────────────────────────────

def _try_import(module: str) -> bool:
    try:
        __import__(module)
        return True
    except ImportError:
        return False
