"""Loguru-based logging. IMPORTANT: always log to stderr so MCP servers keep
stdout reserved for JSON-RPC (see plan §15.1)."""

from __future__ import annotations

import sys

from loguru import logger

from src.infrastructure.config import settings

_configured = False


def setup_logging() -> None:
    global _configured
    if _configured:
        return
    logger.remove()
    logger.add(
        sys.stderr,
        level=settings.log_level.upper(),
        format=(
            "<green>{time:YYYY-MM-DD HH:mm:ss}</green> | "
            "<level>{level: <8}</level> | "
            "<cyan>{name}</cyan>:<cyan>{function}</cyan> - <level>{message}</level>"
        ),
        backtrace=False,
        diagnose=False,
    )
    _configured = True


def get_logger(name: str | None = None):
    setup_logging()
    return logger.bind(name=name) if name else logger


setup_logging()
