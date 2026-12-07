"""Logging setup shared by the command line, the evals and Django.

Every module logs through `logging.getLogger(__name__)`. One configuration sends records of
LOG_LEVEL and above (default INFO) to a rotating file, and warnings and errors to stderr as
one line each (tracebacks only in the file), so the readable trace stays clean in a demo.

Environment:
    LOG_LEVEL: level for the log file (DEBUG, INFO, WARNING, ERROR). Default INFO.
    LOG_FILE: path of the log file. Default logs/agent.log in the project folder.
"""

from __future__ import annotations

import logging
import logging.config
import os
from pathlib import Path
from typing import Any

PROJECT_DIR = Path(__file__).resolve().parent.parent
LOG_FORMAT = "%(asctime)s %(levelname)-7s %(name)s: %(message)s"
APP_LOGGERS = ("agent", "evals", "weather")

_configured = False


class ConsoleFormatter(logging.Formatter):
    """One line per record on stderr; tracebacks go only to the log file."""

    def format(self, record: logging.LogRecord) -> str:
        """Format a copy of the record without its exception or stack details.

        Args:
            record: The log record.

        Returns:
            The formatted line.
        """
        line = logging.makeLogRecord(record.__dict__)
        line.exc_info = line.exc_text = line.stack_info = None
        return super().format(line)


def logging_config() -> dict[str, Any]:
    """Build the `logging.config.dictConfig` settings from the environment.

    Returns:
        A dictConfig dict: a rotating file handler at LOG_LEVEL and a stderr handler for
        warnings and errors, attached to the project's own loggers.
    """
    level = os.environ.get("LOG_LEVEL", "INFO").upper()
    log_file = Path(os.environ.get("LOG_FILE") or PROJECT_DIR / "logs" / "agent.log")
    log_file.parent.mkdir(parents=True, exist_ok=True)
    handlers = ["file", "console"]
    return {
        "version": 1,
        "disable_existing_loggers": False,
        "formatters": {
            "plain": {"format": LOG_FORMAT},
            "console": {"()": ConsoleFormatter, "format": LOG_FORMAT},
        },
        "handlers": {
            "file": {
                "class": "logging.handlers.RotatingFileHandler",
                "filename": str(log_file),
                "maxBytes": 1_000_000,
                "backupCount": 3,
                "encoding": "utf-8",
                "formatter": "plain",
                "level": level,
            },
            "console": {
                "class": "logging.StreamHandler",
                "formatter": "console",
                "level": "WARNING",
            },
        },
        "loggers": {
            name: {"handlers": handlers, "level": level, "propagate": False}
            for name in APP_LOGGERS
        },
    }


def setup_logging() -> None:
    """Apply `logging_config()` once per process; later calls do nothing."""
    global _configured
    if not _configured:
        logging.config.dictConfig(logging_config())
        _configured = True
