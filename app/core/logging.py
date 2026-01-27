"""Structured logging for Message Bridge."""

from __future__ import annotations

import logging
import sys
from contextvars import ContextVar
from functools import lru_cache
from typing import Any

import orjson
from pydantic import BaseModel

# Context variable for request ID correlation
request_id_ctx: ContextVar[str | None] = ContextVar("request_id", default=None)


class LogConfig(BaseModel):
    """Logging configuration."""

    LOGGER_NAME: str = "message_bridge"
    LOG_FORMAT: str = "%(levelprefix)s | %(asctime)s | %(message)s"
    LOG_LEVEL: str = "INFO"


class JSONFormatter(logging.Formatter):
    """JSON formatter for structured logging in production."""

    def format(self, record: logging.LogRecord) -> str:
        log_obj: dict[str, Any] = {
            "timestamp": self.formatTime(record, self.datefmt),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }

        # Add request ID if available
        req_id = request_id_ctx.get()
        if req_id:
            log_obj["request_id"] = req_id

        # Add exception info if present
        if record.exc_info:
            log_obj["exception"] = self.formatException(record.exc_info)

        # Add extra fields
        if hasattr(record, "extra_fields"):
            log_obj.update(record.extra_fields)

        return orjson.dumps(log_obj).decode("utf-8")


class ColoredFormatter(logging.Formatter):
    """Colored formatter for development console output."""

    COLORS = {
        "DEBUG": "\033[36m",  # Cyan
        "INFO": "\033[32m",  # Green
        "WARNING": "\033[33m",  # Yellow
        "ERROR": "\033[31m",  # Red
        "CRITICAL": "\033[35m",  # Magenta
    }
    RESET = "\033[0m"

    def format(self, record: logging.LogRecord) -> str:
        color = self.COLORS.get(record.levelname, self.RESET)
        record.levelprefix = f"{color}{record.levelname:8}{self.RESET}"

        # Add request ID if available
        req_id = request_id_ctx.get()
        if req_id:
            record.msg = f"[{req_id[:8]}] {record.msg}"

        return super().format(record)


def setup_logging(environment: str = "local") -> logging.Logger:
    """Configure and return the application logger."""
    config = LogConfig()

    logger = logging.getLogger(config.LOGGER_NAME)
    logger.setLevel(config.LOG_LEVEL)

    # Clear existing handlers
    logger.handlers.clear()

    # Create handler
    handler = logging.StreamHandler(sys.stdout)

    # Use JSON formatter for production, colored for development
    if environment == "prod":
        handler.setFormatter(JSONFormatter())
    else:
        handler.setFormatter(
            ColoredFormatter("%(levelprefix)s | %(asctime)s | %(message)s")
        )

    logger.addHandler(handler)
    logger.propagate = False

    return logger


# Deferred logger initialization
_logger: logging.Logger | None = None


def get_logger() -> logging.Logger:
    """Get the application logger (lazy initialization)."""
    global _logger
    if _logger is None:
        # Default to local environment; will be reconfigured on app startup
        _logger = setup_logging("local")
    return _logger


def configure_logger(environment: str) -> None:
    """Configure logger with specific environment (called at app startup)."""
    global _logger
    _logger = setup_logging(environment)


def log_with_context(level: str, message: str, **extra: Any) -> None:
    """Log with additional context fields."""
    logger = get_logger()
    record = logger.makeRecord(
        logger.name,
        getattr(logging, level.upper()),
        "",
        0,
        message,
        (),
        None,
    )
    record.extra_fields = extra  # type: ignore
    logger.handle(record)
