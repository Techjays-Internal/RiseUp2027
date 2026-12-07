"""Storage errors. Messages are user-facing."""

from __future__ import annotations


class StorageError(RuntimeError):
    """Base class for storage failures."""


class StorageLockedError(StorageError):
    """Another process already holds the DuckDB file open for writing."""


class SchemaVersionError(StorageError):
    """The database schema is newer than this build understands."""


class BackendNotImplementedError(StorageError):
    """The configured storage backend is a stub in this build."""
