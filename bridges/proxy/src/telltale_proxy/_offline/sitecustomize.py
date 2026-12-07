"""Loaded by Python at start-up when this folder is on PYTHONPATH (``serve --offline``).

uvloop connects sockets in C, past the Python-level guard, so it is disabled here and
uvicorn falls back to the standard asyncio loop.
"""

import sys

sys.modules["uvloop"] = None  # type: ignore[assignment]

from telltale_proxy import netguard  # noqa: E402

netguard.install()
