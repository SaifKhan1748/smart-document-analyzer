"""
src/embeddings/embedder.py – Embedding Model Wrapper (Step 4)

Wraps HuggingFace sentence-transformers (primary) and OpenAI (fallback)
into a single unified EmbeddingModel class that:
  - Is LangChain-compatible (implements Embeddings interface).
  - Supports batched encoding with configurable batch size.
  - Caches the model in memory so it's only loaded once per process.
  - Provides a standalone embed() method for use outside LangChain.

Usage:
    from src.embeddings.embedder import get_embedding_model
    model = get_embedding_model()
    vectors = model.embed_documents(["hello world", "another sentence"])
"""

from __future__ import annotations

from typing import Any

from langchain_core.embeddings import Embeddings

from config import settings
from src.utils.logger import get_logger

logger = get_logger(__name__)

# Module-level singleton – one model per process
_EMBEDDING_MODEL_INSTANCE: "HuggingFaceEmbeddingModel | None" = None


# ─────────────────────────────────────────────────────────────────────────────
#  HuggingFace sentence-transformers backend
# ─────────────────────────────────────────────────────────────────────────────

class HuggingFaceEmbeddingModel(Embeddings):
    """
    LangChain-compatible embedding model backed by sentence-transformers.

    Supports any HuggingFace model.  Default: BAAI/bge-small-en-v1.5
    (fast, accurate, 33 MB – outperforms all-MiniLM on most retrieval tasks).
    """

    def __init__(
        self,
        model_name: str | None = None,
        batch_size: int = 64,
        device: str = "cpu",
        normalize_embeddings: bool = True,
    ) -> None:
        self.model_name = model_name or settings.EMBEDDING_MODEL
        self.batch_size = batch_size
        self.device = device
        self.normalize_embeddings = normalize_embeddings
        self._model = None  # lazy-loaded

    def _load_model(self):
        """Lazy-load the sentence-transformers model."""
        if self._model is None:
            try:
                from sentence_transformers import SentenceTransformer
                logger.info(f"Loading embedding model: {self.model_name}")
                self._model = SentenceTransformer(
                    self.model_name,
                    device=self.device,
                )
                logger.success(f"Embedding model loaded: {self.model_name}")
            except Exception as e:
                logger.error(f"Failed to load embedding model '{self.model_name}': {e}")
                raise
        return self._model

    # ── LangChain Embeddings interface ────────────────────────────────────────

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """Embed a list of documents. Returns list of float vectors."""
        model = self._load_model()
        if not texts:
            return []

        # Encode in batches to avoid OOM on large document sets
        all_embeddings: list[list[float]] = []
        for start in range(0, len(texts), self.batch_size):
            batch = texts[start : start + self.batch_size]
            # BGE models require a query/passage prefix for best results
            prefixed = [self._add_prefix(t, is_query=False) for t in batch]
            vecs = model.encode(
                prefixed,
                batch_size=self.batch_size,
                normalize_embeddings=self.normalize_embeddings,
                show_progress_bar=False,
                convert_to_numpy=True,
            )
            all_embeddings.extend(vecs.tolist())

        logger.debug(f"Embedded {len(texts)} documents → {len(all_embeddings)} vectors")
        return all_embeddings

    def embed_query(self, text: str) -> list[float]:
        """Embed a single query string."""
        model = self._load_model()
        prefixed = self._add_prefix(text, is_query=True)
        vec = model.encode(
            prefixed,
            normalize_embeddings=self.normalize_embeddings,
            show_progress_bar=False,
            convert_to_numpy=True,
        )
        return vec.tolist()

    # ── Helpers ───────────────────────────────────────────────────────────────

    def _add_prefix(self, text: str, is_query: bool) -> str:
        """
        BGE models perform best with task-specific prefixes:
          - Queries:   "Represent this sentence for searching relevant passages: "
          - Documents: no prefix (or "Represent this sentence: ")
        Other models don't need a prefix, so this is a no-op for them.
        """
        if "bge" in self.model_name.lower():
            if is_query:
                return f"Represent this sentence for searching relevant passages: {text}"
        return text

    @property
    def embedding_dim(self) -> int:
        """Return the dimensionality of the embedding vectors."""
        model = self._load_model()
        return model.get_sentence_embedding_dimension()


# ─────────────────────────────────────────────────────────────────────────────
#  OpenAI backend (optional fallback)
# ─────────────────────────────────────────────────────────────────────────────

class OpenAIEmbeddingModel(Embeddings):
    """Thin wrapper around LangChain's OpenAI embeddings."""

    def __init__(self) -> None:
        from langchain_openai import OpenAIEmbeddings
        self._model = OpenAIEmbeddings(
            model="text-embedding-3-small",
            openai_api_key=settings.OPENAI_API_KEY,
        )

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return self._model.embed_documents(texts)

    def embed_query(self, text: str) -> list[float]:
        return self._model.embed_query(text)


# ─────────────────────────────────────────────────────────────────────────────
#  Factory function
# ─────────────────────────────────────────────────────────────────────────────

def get_embedding_model() -> Embeddings:
    """
    Return the configured embedding model (module-level singleton).

    Uses EMBEDDING_PROVIDER from settings to choose between
    sentence-transformers and OpenAI.
    """
    global _EMBEDDING_MODEL_INSTANCE
    if _EMBEDDING_MODEL_INSTANCE is None:
        if settings.EMBEDDING_PROVIDER == "openai":
            if not settings.OPENAI_API_KEY:
                raise ValueError("OPENAI_API_KEY must be set for OpenAI embeddings")
            logger.info("Using OpenAI embedding model")
            _EMBEDDING_MODEL_INSTANCE = OpenAIEmbeddingModel()
        else:
            _EMBEDDING_MODEL_INSTANCE = HuggingFaceEmbeddingModel()
    return _EMBEDDING_MODEL_INSTANCE
