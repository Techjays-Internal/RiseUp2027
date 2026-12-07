"""Storage layer (M03): DuckDB repository, migrations, retention, prices, sensor queue.

Only this package imports ``duckdb``. Everything else uses ``create_storage(settings)``.
"""

from telltale_server.storage.duckdb_store import DuckDBStorage
from telltale_server.storage.errors import (
    BackendNotImplementedError,
    SchemaVersionError,
    StorageError,
    StorageLockedError,
)
from telltale_server.storage.factory import create_storage
from telltale_server.storage.prices import PriceTable
from telltale_server.storage.queue import AsyncioSpanQueue, PendingSweeper, SpanQueue
from telltale_server.storage.retention import payload_expiry, run_retention

__all__ = [
    "AsyncioSpanQueue",
    "BackendNotImplementedError",
    "DuckDBStorage",
    "PendingSweeper",
    "PriceTable",
    "SchemaVersionError",
    "SpanQueue",
    "StorageError",
    "StorageLockedError",
    "create_storage",
    "payload_expiry",
    "run_retention",
]
