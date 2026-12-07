"""Payload retention (``retention.payload_days``): expired payloads are deleted, spans stay."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta

import structlog

from telltale_server.storage.duckdb_store import DuckDBStorage

log = structlog.get_logger(__name__)


def payload_expiry(payload_days: int, now: datetime | None = None) -> datetime:
    """When a payload stored ``now`` expires."""
    return (now or datetime.now(UTC)) + timedelta(days=payload_days)


def run_retention(storage: DuckDBStorage, now: datetime | None = None) -> int:
    """Delete payloads past ``expires_at``. Returns how many were deleted."""
    deleted = storage.delete_expired_payloads(now)
    log.info("retention.payloads_deleted", deleted=deleted)
    return deleted


async def retention_loop(storage: DuckDBStorage, interval_s: float = 3600.0) -> None:
    """Run the retention job forever (M09 starts this as a background task)."""
    while True:
        try:
            await asyncio.to_thread(run_retention, storage)
        except Exception as exc:  # keep the loop alive; retention retries next interval
            log.warning("retention.failed", error=str(exc))
        await asyncio.sleep(interval_s)
