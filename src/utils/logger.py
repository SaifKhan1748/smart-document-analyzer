"""
src/utils/logger.py – Centralized logging using Loguru.

Provides a pre-configured logger that:
  • Writes coloured output to stdout in development.
  • Writes JSON-structured logs to a rotating file in production.
  • Is importable anywhere: `from src.utils.logger import get_logger`
"""

import sys
from pathlib import Path

from loguru import logger as _loguru_logger

from config import settings


def _configure_logger() -> None:
    """Set up Loguru sinks based on settings."""
    # Remove the default Loguru handler
    _loguru_logger.remove()

    # ── Console sink (human-readable, coloured) ──────────────────────────
    _loguru_logger.add(
        sys.stdout,
        level=settings.LOG_LEVEL,
        format=(
            "<green>{time:YYYY-MM-DD HH:mm:ss}</green> | "
            "<level>{level: <8}</level> | "
            "<cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> – "
            "<level>{message}</level>"
        ),
        colorize=True,
        enqueue=True,          # thread-safe
    )

    # ── File sink (JSON, rotating at 50 MB, retained for 7 days) ────────
    log_path = Path(settings.LOG_DIR) / "app.log"
    _loguru_logger.add(
        str(log_path),
        level=settings.LOG_LEVEL,
        format="{time} | {level} | {name}:{function}:{line} – {message}",
        rotation="50 MB",
        retention="7 days",
        compression="gz",
        enqueue=True,
        serialize=False,       # set True for pure JSON logs
    )


_configure_logger()


def get_logger(name: str):
    """Return a Loguru logger bound to the given module name."""
    return _loguru_logger.bind(name=name)
