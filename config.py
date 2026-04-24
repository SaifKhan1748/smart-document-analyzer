"""
config.py – Central configuration for Smart Document Analyzer.

All settings are loaded from environment variables / .env file via
Pydantic Settings, giving us type safety, validation, and IDE auto-
complete throughout the codebase.

Usage:
    from config import settings
    print(settings.GROQ_MODEL)
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application-wide settings loaded from .env or environment."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",        # silently ignore unknown env vars
    )

    # ── App ──────────────────────────────────────────────────────────
    APP_TITLE: str = "Smart Document Analyzer"
    LOG_LEVEL: str = "INFO"
    DATA_DIR: Path = Path("./data")
    UPLOAD_DIR: Path = Path("./data/uploads")
    PROCESSED_DIR: Path = Path("./data/processed")
    LOG_DIR: Path = Path("./logs")

    # ── LLM Provider ─────────────────────────────────────────────────
    LLM_PROVIDER: Literal["groq", "openai", "ollama"] = "groq"
    GROQ_API_KEY: str = ""
    GROQ_MODEL: str = "llama-3.3-70b-versatile"
    OPENAI_API_KEY: str = ""
    OPENAI_MODEL: str = "gpt-4o-mini"
    OLLAMA_BASE_URL: str = "http://localhost:11434"
    OLLAMA_MODEL: str = "llama3"

    # ── Embeddings ───────────────────────────────────────────────────
    EMBEDDING_PROVIDER: Literal["sentence-transformers", "openai"] = "sentence-transformers"
    EMBEDDING_MODEL: str = "BAAI/bge-small-en-v1.5"

    # ── Reranker ─────────────────────────────────────────────────────
    RERANKER: Literal["bge", "cohere", "none"] = "bge"
    RERANKER_MODEL: str = "BAAI/bge-reranker-base"
    COHERE_API_KEY: str = ""

    # ── Vector Store ─────────────────────────────────────────────────
    CHROMA_PERSIST_DIR: Path = Path("./data/vectorstore")
    CHROMA_COLLECTION_NAME: str = "smart_doc_analyzer"

    # ── PDF Parsing ──────────────────────────────────────────────────
    PDF_PARSER: Literal["unstructured", "llamaparse", "pymupdf"] = "pymupdf"
    FORCE_OCR: bool = False
    TESSERACT_CMD: str = ""
    LLAMA_CLOUD_API_KEY: str = ""

    # ── Chunking ─────────────────────────────────────────────────────
    CHUNK_SIZE: int = Field(default=800, ge=100, le=8000)
    CHUNK_OVERLAP: int = Field(default=150, ge=0, le=2000)
    SEMANTIC_CHUNKING: bool = False

    # ── Retrieval ────────────────────────────────────────────────────
    RETRIEVER_TOP_K: int = Field(default=10, ge=1, le=50)
    RERANKER_TOP_N: int = Field(default=4, ge=1, le=20)
    HYBRID_SEARCH: bool = True
    BM25_WEIGHT: float = Field(default=0.3, ge=0.0, le=1.0)

    # ── Observability ────────────────────────────────────────────────
    LANGCHAIN_TRACING_V2: bool = False
    LANGCHAIN_ENDPOINT: str = "https://api.smith.langchain.com"
    LANGCHAIN_API_KEY: str = ""
    LANGCHAIN_PROJECT: str = "smart-doc-analyzer"

    # ── Validators ───────────────────────────────────────────────────
    @field_validator("CHUNK_OVERLAP")
    @classmethod
    def overlap_must_be_less_than_size(cls, v: int, info) -> int:
        size = info.data.get("CHUNK_SIZE", 800)
        if v >= size:
            raise ValueError(
                f"CHUNK_OVERLAP ({v}) must be less than CHUNK_SIZE ({size})"
            )
        return v

    # ── Helpers ──────────────────────────────────────────────────────
    def ensure_dirs(self) -> None:
        """Create all required data directories if they don't exist."""
        for d in [self.DATA_DIR, self.UPLOAD_DIR, self.PROCESSED_DIR,
                  self.CHROMA_PERSIST_DIR, self.LOG_DIR]:
            Path(d).mkdir(parents=True, exist_ok=True)

    @property
    def active_llm_model(self) -> str:
        """Return the model name for the configured LLM provider."""
        return {
            "groq": self.GROQ_MODEL,
            "openai": self.OPENAI_MODEL,
            "ollama": self.OLLAMA_MODEL,
        }[self.LLM_PROVIDER]


# ── Module-level singleton ────────────────────────────────────────────
# Import this throughout the project: `from config import settings`
settings = Settings()
settings.ensure_dirs()
