"""Ingest (M03): OTLP and Claude Code hook intake, normalisation, matching, coverage."""

from telltale_server.ingest.otlp import IngestError
from telltale_server.ingest.router import create_ingest_router
from telltale_server.ingest.service import IngestResult, IngestService, UnfittedDetected

__all__ = [
    "IngestError",
    "IngestResult",
    "IngestService",
    "UnfittedDetected",
    "create_ingest_router",
]
