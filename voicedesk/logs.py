"""Keep console output readable: the trace files hold the detail."""
import os
import sys

from loguru import logger


def quiet_logs() -> None:
    logger.remove()
    logger.add(sys.stderr, level=os.getenv("LOG_LEVEL", "WARNING"))
