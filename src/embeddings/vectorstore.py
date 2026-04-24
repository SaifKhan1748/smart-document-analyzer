"""
src/embeddings/vectorstore.py – ChromaDB + BM25 Hybrid Vector Store (Step 4)

Manages a persistent ChromaDB collection and a companion BM25 index.
Together they power hybrid retrieval: dense semantic search + sparse
keyword matching, fused via Reciprocal Rank Fusion (RRF).

Key capabilities:
  • Multi-document indexing with unique chunk IDs (hash-based, idempotent).
  • Metadata filtering (filter by source PDF, page range, chunk type).
  • Hybrid search (configurable BM25 weight, falls back to pure vector if BM25 unavailable).
  • Document deletion by source filename.
  • Stats / inventory queries.

Usage:
    from src.embeddings.vectorstore import VectorStoreManager
    vs = VectorStoreManager()
    vs.index_documents(chunks)        # list[Document]
    results = vs.search("your query", k=5)
"""

from __future__ import annotations

import json
import pickle
from pathlib import Path
from typing import Any

from langchain_community.vectorstores import Chroma
from langchain_core.documents import Document

from config import settings
from src.embeddings.embedder import get_embedding_model
from src.utils.helpers import compute_file_hash, safe_mkdir
from src.utils.logger import get_logger

logger = get_logger(__name__)


class VectorStoreManager:
    """
    Manages ChromaDB (vector search) + BM25 (keyword search) with
    hybrid score fusion and full CRUD for documents.
    """

    # BM25 index is persisted alongside the Chroma data
    _BM25_CACHE_PATH_TEMPLATE = "{persist_dir}/bm25_index.pkl"

    def __init__(self) -> None:
        self._embedding_model = get_embedding_model()
        self._persist_dir = safe_mkdir(settings.CHROMA_PERSIST_DIR)
        self._collection_name = settings.CHROMA_COLLECTION_NAME
        self._hybrid = settings.HYBRID_SEARCH
        self._bm25_weight = settings.BM25_WEIGHT
        self._bm25_index = None
        self._bm25_corpus: list[str] = []
        self._bm25_docs: list[Document] = []
        self._chroma: Chroma | None = None

        # Load existing BM25 index if present
        self._load_bm25()
        logger.info(
            f"VectorStoreManager | collection={self._collection_name} "
            f"hybrid={self._hybrid} bm25_weight={self._bm25_weight}"
        )

    # ── Public API ─────────────────────────────────────────────────────────────

    def index_documents(self, chunks: list[Document]) -> int:
        """
        Add chunks to ChromaDB and BM25 index.
        Chunks already in the index (same ID) are skipped (idempotent).

        Returns: number of new chunks actually added.
        """
        if not chunks:
            return 0

        chroma = self._get_chroma()

        # Build unique IDs and filter out already-indexed chunks
        ids = [self._chunk_id(chunk) for chunk in chunks]

        # Check which IDs already exist
        existing_ids: set[str] = set()
        try:
            result = chroma._collection.get(ids=ids, include=[])
            existing_ids = set(result.get("ids", []))
        except Exception:
            pass

        new_chunks = [c for c, cid in zip(chunks, ids) if cid not in existing_ids]
        new_ids = [cid for cid in ids if cid not in existing_ids]

        if not new_chunks:
            logger.info("All chunks already indexed – nothing to add")
            return 0

        logger.info(f"Indexing {len(new_chunks)} new chunks (skipped {len(chunks) - len(new_chunks)} existing)")

        # Add to ChromaDB in batches
        batch_size = 100
        for start in range(0, len(new_chunks), batch_size):
            batch = new_chunks[start : start + batch_size]
            batch_ids = new_ids[start : start + batch_size]
            chroma.add_documents(batch, ids=batch_ids)
            logger.debug(f"ChromaDB batch {start // batch_size + 1}: added {len(batch)} chunks")

        # Update BM25 index
        if self._hybrid:
            self._update_bm25(new_chunks)
            self._save_bm25()

        logger.success(f"Indexed {len(new_chunks)} chunks successfully")
        return len(new_chunks)

    def search(
        self,
        query: str,
        k: int | None = None,
        filter_meta: dict[str, Any] | None = None,
    ) -> list[Document]:
        """
        Retrieve top-k most relevant chunks for a query.
        Uses hybrid (vector + BM25) or pure vector search based on settings.

        Args:
            query:       The search query string.
            k:           Number of results (default: settings.RETRIEVER_TOP_K).
            filter_meta: Optional metadata filter dict, e.g. {"source": "doc.pdf"}.

        Returns:
            List of Document objects with similarity scores in metadata.
        """
        k = k or settings.RETRIEVER_TOP_K
        chroma = self._get_chroma()

        if self._hybrid and self._bm25_index is not None:
            return self._hybrid_search(query, k, filter_meta, chroma)
        else:
            return self._vector_search(query, k, filter_meta, chroma)

    def delete_document(self, source_filename: str) -> int:
        """
        Remove all chunks from a specific PDF from both indexes.

        Returns: number of chunks deleted.
        """
        chroma = self._get_chroma()
        try:
            result = chroma._collection.get(
                where={"source": source_filename}, include=[]
            )
            ids_to_delete = result.get("ids", [])
            if ids_to_delete:
                chroma._collection.delete(ids=ids_to_delete)
                logger.info(f"Deleted {len(ids_to_delete)} chunks for '{source_filename}'")

            # Rebuild BM25 without this document's chunks
            if self._hybrid:
                self._bm25_docs = [
                    d for d in self._bm25_docs
                    if d.metadata.get("source") != source_filename
                ]
                self._rebuild_bm25()
                self._save_bm25()

            return len(ids_to_delete)
        except Exception as e:
            logger.error(f"Failed to delete document '{source_filename}': {e}")
            return 0

    def list_documents(self) -> list[dict]:
        """Return a list of indexed documents with chunk counts."""
        chroma = self._get_chroma()
        try:
            result = chroma._collection.get(include=["metadatas"])
            metadatas = result.get("metadatas", [])
            doc_map: dict[str, dict] = {}
            for meta in metadatas:
                src = meta.get("source", "unknown")
                if src not in doc_map:
                    doc_map[src] = {
                        "source": src,
                        "chunks": 0,
                        "pages": set(),
                        "file_hash": meta.get("file_hash", ""),
                    }
                doc_map[src]["chunks"] += 1
                if meta.get("page_number"):
                    doc_map[src]["pages"].add(meta["page_number"])

            return [
                {**v, "pages": len(v["pages"])}
                for v in doc_map.values()
            ]
        except Exception as e:
            logger.warning(f"Could not list documents: {e}")
            return []

    def get_stats(self) -> dict:
        """Return collection statistics."""
        chroma = self._get_chroma()
        count = chroma._collection.count()
        return {
            "total_chunks": count,
            "collection_name": self._collection_name,
            "hybrid_search": self._hybrid,
            "bm25_chunks": len(self._bm25_corpus),
            "embedding_model": settings.EMBEDDING_MODEL,
        }

    def clear(self) -> None:
        """Delete all chunks from the collection (irreversible)."""
        chroma = self._get_chroma()
        chroma._collection.delete(where={})   # delete all
        self._bm25_index = None
        self._bm25_corpus = []
        self._bm25_docs = []
        self._save_bm25()
        logger.warning("Vector store cleared – all chunks deleted")

    # ── ChromaDB helpers ───────────────────────────────────────────────────────

    def _get_chroma(self) -> Chroma:
        """Return (cached) Chroma instance."""
        if self._chroma is None:
            self._chroma = Chroma(
                collection_name=self._collection_name,
                embedding_function=self._embedding_model,
                persist_directory=str(self._persist_dir),
                collection_metadata={"hnsw:space": "cosine"},
            )
        return self._chroma

    def _vector_search(
        self, query: str, k: int, filter_meta: dict | None, chroma: Chroma
    ) -> list[Document]:
        """Pure vector similarity search via ChromaDB."""
        try:
            kwargs: dict[str, Any] = {"k": k}
            if filter_meta:
                kwargs["filter"] = filter_meta
            results = chroma.similarity_search_with_score(query, **kwargs)
            docs = []
            for doc, score in results:
                doc.metadata["retrieval_score"] = float(score)
                doc.metadata["retrieval_method"] = "vector"
                docs.append(doc)
            return docs
        except Exception as e:
            logger.error(f"Vector search failed: {e}")
            return []

    # ── BM25 helpers ──────────────────────────────────────────────────────────

    def _hybrid_search(
        self, query: str, k: int, filter_meta: dict | None, chroma: Chroma
    ) -> list[Document]:
        """
        Hybrid search: vector + BM25, fused with Reciprocal Rank Fusion.
        """
        # Retrieve more candidates than k to give RRF room to work
        candidate_k = min(k * 3, 50)

        vector_results = self._vector_search(query, candidate_k, filter_meta, chroma)
        bm25_results = self._bm25_search(query, candidate_k, filter_meta)

        fused = self._reciprocal_rank_fusion(vector_results, bm25_results, k=k)
        logger.debug(
            f"Hybrid search: vector={len(vector_results)}, "
            f"bm25={len(bm25_results)}, fused={len(fused)}"
        )
        return fused

    def _bm25_search(
        self, query: str, k: int, filter_meta: dict | None
    ) -> list[Document]:
        """Keyword search using BM25."""
        if self._bm25_index is None or not self._bm25_corpus:
            return []
        try:
            from rank_bm25 import BM25Okapi
            tokenized_query = query.lower().split()
            scores = self._bm25_index.get_scores(tokenized_query)

            # Filter by metadata if requested
            results: list[tuple[float, Document]] = []
            for i, (score, doc) in enumerate(zip(scores, self._bm25_docs)):
                if filter_meta:
                    if not all(doc.metadata.get(k) == v for k, v in filter_meta.items()):
                        continue
                results.append((score, doc))

            results.sort(key=lambda x: x[0], reverse=True)
            top = results[:k]

            docs = []
            for score, doc in top:
                d = Document(page_content=doc.page_content, metadata=dict(doc.metadata))
                d.metadata["retrieval_score"] = float(score)
                d.metadata["retrieval_method"] = "bm25"
                docs.append(d)
            return docs
        except Exception as e:
            logger.warning(f"BM25 search failed: {e}")
            return []

    def _reciprocal_rank_fusion(
        self,
        vector_results: list[Document],
        bm25_results: list[Document],
        k: int,
        rrf_k: int = 60,
    ) -> list[Document]:
        """
        Combine two ranked lists using Reciprocal Rank Fusion.
        RRF score = 1/(rrf_k + rank). Weight BM25 by self._bm25_weight.
        """
        scores: dict[str, float] = {}
        doc_map: dict[str, Document] = {}

        def _id(doc: Document) -> str:
            return doc.metadata.get("chunk_index", "") or doc.page_content[:80]

        # Vector results (weight: 1 - bm25_weight)
        for rank, doc in enumerate(vector_results):
            did = _id(doc)
            scores[did] = scores.get(did, 0) + (1 - self._bm25_weight) / (rrf_k + rank + 1)
            doc_map[did] = doc

        # BM25 results (weight: bm25_weight)
        for rank, doc in enumerate(bm25_results):
            did = _id(doc)
            scores[did] = scores.get(did, 0) + self._bm25_weight / (rrf_k + rank + 1)
            if did not in doc_map:
                doc_map[did] = doc

        # Sort by fused score and return top-k
        sorted_ids = sorted(scores, key=lambda x: scores[x], reverse=True)[:k]
        results = []
        for did in sorted_ids:
            doc = Document(
                page_content=doc_map[did].page_content,
                metadata={**doc_map[did].metadata, "rrf_score": scores[did], "retrieval_method": "hybrid"},
            )
            results.append(doc)
        return results

    def _update_bm25(self, new_docs: list[Document]) -> None:
        self._bm25_docs.extend(new_docs)
        self._rebuild_bm25()

    def _rebuild_bm25(self) -> None:
        from rank_bm25 import BM25Okapi
        self._bm25_corpus = [d.page_content.lower().split() for d in self._bm25_docs]
        if self._bm25_corpus:
            self._bm25_index = BM25Okapi(self._bm25_corpus)

    def _bm25_cache_path(self) -> Path:
        return self._persist_dir / "bm25_index.pkl"

    def _save_bm25(self) -> None:
        try:
            with open(self._bm25_cache_path(), "wb") as f:
                pickle.dump({"docs": self._bm25_docs, "corpus": self._bm25_corpus}, f)
        except Exception as e:
            logger.warning(f"Could not save BM25 index: {e}")

    def _load_bm25(self) -> None:
        cache = self._bm25_cache_path()
        if not cache.exists():
            return
        try:
            with open(cache, "rb") as f:
                data = pickle.load(f)
            self._bm25_docs = data.get("docs", [])
            self._bm25_corpus = data.get("corpus", [])
            if self._bm25_corpus:
                from rank_bm25 import BM25Okapi
                self._bm25_index = BM25Okapi(self._bm25_corpus)
                logger.info(f"BM25 index loaded: {len(self._bm25_corpus)} documents")
        except Exception as e:
            logger.warning(f"Could not load BM25 index: {e}")

    # ── Utility ───────────────────────────────────────────────────────────────

    @staticmethod
    def _chunk_id(chunk: Document) -> str:
        """Stable, unique ID for a chunk based on its content + source metadata."""
        import hashlib
        key = (
            chunk.metadata.get("file_hash", "")
            + str(chunk.metadata.get("page_number", ""))
            + str(chunk.metadata.get("chunk_index", ""))
            + chunk.page_content[:100]
        )
        return hashlib.md5(key.encode()).hexdigest()
