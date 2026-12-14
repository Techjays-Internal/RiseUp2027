"""Pick the storage backend from config (``storage.backend`` / ``storage.url``)."""

from __future__ import annotations

from telltale_core.config import Settings, load_config
from telltale_server.storage.duckdb_store import DuckDBStorage
from telltale_server.storage.errors import BackendNotImplementedError


def create_storage(settings: Settings | None = None, *, read_only: bool = False) -> DuckDBStorage:
    """Return an opened storage backend for ``settings`` (default: ``load_config()``).

    Only DuckDB is implemented in this build; Postgres/ClickHouse are stubs.
    """
    settings = settings or load_config()
    backend = settings.storage.backend
    if backend != "duckdb":
        raise BackendNotImplementedError(
            f"storage.backend: '{backend}' is not implemented in this build (available: duckdb)"
        )
    storage = DuckDBStorage(settings.storage.url, read_only=read_only)
    storage.open()
    return storage
