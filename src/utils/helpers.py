"""
src/utils/helpers.py – Shared helper utilities.

Includes: file hashing, safe directory creation, text normalisation,
timing decorators, and other small reusable functions.
"""

from __future__ import annotations

import hashlib
import re
import time
import unicodedata
from functools import wraps
from pathlib import Path
from typing import Any, Callable

from src.utils.logger import get_logger

logger = get_logger(__name__)


# ── File utilities ────────────────────────────────────────────────────────────

def compute_file_hash(path: str | Path, algorithm: str = "sha256") -> str:
    """Return the hex digest of a file – used as a stable document ID."""
    h = hashlib.new(algorithm)
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def safe_mkdir(path: str | Path) -> Path:
    """Create directory (and parents) if it doesn't exist. Return Path."""
    p = Path(path)
    p.mkdir(parents=True, exist_ok=True)
    return p


# ── Text utilities ────────────────────────────────────────────────────────────

def normalize_text(text: str) -> str:
    """
    Clean and normalise raw extracted text:
      1. Unicode NFKC normalisation (e.g. ligatures → plain chars).
      2. Replace non-breaking / exotic whitespace with regular spaces.
      3. Collapse multiple blank lines to at most two.
      4. Strip leading/trailing whitespace.
    """
    # Step 1: Unicode normalisation
    text = unicodedata.normalize("NFKC", text)

    # Step 2: Replace exotic whitespace characters
    text = re.sub(r"[\u00a0\u200b\u200c\u200d\ufeff\t]", " ", text)

    # Step 3: Collapse runs of spaces on a single line
    text = re.sub(r" {2,}", " ", text)

    # Step 4: Normalise line endings and collapse blank lines
    text = re.sub(r"\r\n?", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)

    return text.strip()


def remove_header_footer_patterns(text: str) -> str:
    """
    Heuristically remove common page header/footer artefacts:
      - Standalone page numbers like "- 3 -" or "Page 3 of 10".
      - Short lines that appear to be running headers (≤ 6 words, ALL CAPS).
    """
    # Page number patterns
    text = re.sub(r"(?m)^[-–—]?\s*\d+\s*[-–—]?\s*$", "", text)
    text = re.sub(r"(?i)page\s+\d+\s+of\s+\d+", "", text)

    # Short ALL-CAPS lines (common running headers)
    lines = text.split("\n")
    cleaned = []
    for line in lines:
        stripped = line.strip()
        word_count = len(stripped.split())
        if word_count <= 6 and stripped == stripped.upper() and len(stripped) > 3:
            continue  # likely a running header – skip
        cleaned.append(line)

    return "\n".join(cleaned)


def truncate_text(text: str, max_chars: int = 500) -> str:
    """Truncate text to max_chars with an ellipsis."""
    if len(text) <= max_chars:
        return text
    return text[:max_chars].rstrip() + "…"


# ── Timing decorator ──────────────────────────────────────────────────────────

def timed(func: Callable) -> Callable:
    """Decorator that logs the wall-clock time of a function call."""
    @wraps(func)
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        start = time.perf_counter()
        result = func(*args, **kwargs)
        elapsed = time.perf_counter() - start
        logger.debug(f"{func.__qualname__} completed in {elapsed:.3f}s")
        return result
    return wrapper


# ── Chunking / batching utility ───────────────────────────────────────────────

def batched(items: list, batch_size: int):
    """Yield successive batches of `batch_size` from `items`."""
    for i in range(0, len(items), batch_size):
        yield items[i : i + batch_size]
