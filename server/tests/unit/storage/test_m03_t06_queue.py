"""M03-T06 — Sensor queue interface."""

from __future__ import annotations

import asyncio
import json
import time
from pathlib import Path

import pytest

from telltale_core.backends import QueueBackend
from telltale_core.config import load_config
from telltale_server.ingest import IngestService
from telltale_server.storage import AsyncioSpanQueue, DuckDBStorage, PendingSweeper
from telltale_server.storage.queue import consume_one

FIXTURES = Path(__file__).resolve().parents[4] / "fixtures" / "otlp"


@pytest.fixture
def storage(tmp_path):
    with DuckDBStorage(tmp_path / "q.duckdb") as s:
        yield s


async def _ingest_all(svc: IngestService) -> None:
    for path in sorted(FIXTURES.glob("*.json")):
        data = json.loads(path.read_text())
        if isinstance(data, list):
            await svc.ingest_hooks(data)
        else:
            await svc.ingest_otlp(path.read_bytes(), "application/json")


async def _drain(queue: AsyncioSpanQueue) -> list[str]:
    out = []
    while (span_id := queue.get_nowait()) is not None:
        out.append(span_id)
        await queue.ack(span_id)
    return out


def test_M03_T06_G1_every_stored_span_enqueued_exactly_once(storage):
    """M03-T06-G1: every stored span is enqueued exactly once (re-delivery and sweeps add none)."""
    queue = AsyncioSpanQueue(maxsize=10_000)
    assert isinstance(queue, QueueBackend)
    svc = IngestService(storage, queue, load_config())

    async def run():
        await _ingest_all(svc)
        await _ingest_all(svc)  # duplicates: stored once, never re-enqueued
        await PendingSweeper(storage, queue).sweep()
        return await _drain(queue)

    delivered = asyncio.run(run())
    assert len(delivered) == len(set(delivered))
    assert sorted(delivered) == storage.all_span_ids()
    assert storage.pending_span_ids() == []


def test_M03_T06_B1_queue_full_spans_stored_and_swept_later(storage):
    """M03-T06-B1: queue full -> spans still stored (sensing_pending) and later sensed."""
    queue = AsyncioSpanQueue(maxsize=3)
    svc = IngestService(storage, queue, load_config())
    sweeper = PendingSweeper(storage, queue)

    async def run():
        await svc.ingest_otlp((FIXTURES / "loop.json").read_bytes(), "application/json")
        assert queue.size() == 3
        assert len(storage.pending_span_ids()) == 4  # stored, waiting for room
        assert storage.counts()["spans"] == 7
        sensed = await _drain(queue)
        while storage.pending_span_ids():
            assert await sweeper.sweep() > 0
            sensed += await _drain(queue)
        return sensed

    sensed = asyncio.run(run())
    assert sorted(sensed) == storage.all_span_ids()
    assert len(sensed) == len(set(sensed)) == 7


def test_M03_T06_B2_consumer_crash_redelivers_span():
    """M03-T06-B2: consumer crash mid-span -> span re-delivered (not acked)."""

    async def run():
        queue = AsyncioSpanQueue(maxsize=10)
        await queue.put("span-a")
        await queue.put("span-b")

        async def crash(_span_id: str) -> None:
            raise RuntimeError("sensor crashed")

        with pytest.raises(RuntimeError):
            await consume_one(queue, crash)
        assert await queue.get() == "span-a"  # re-delivered first
        await queue.ack("span-a")

        # A consumer that dies without ack/nack: redelivered after the visibility timeout.
        lease = AsyncioSpanQueue(maxsize=10, visibility_timeout_s=0.05)
        await lease.put("span-c")
        assert await lease.get() == "span-c"  # consumer dies here, never acks
        time.sleep(0.06)
        assert await asyncio.wait_for(lease.get(), 1) == "span-c"
        await lease.ack("span-c")
        assert lease.size() == 0 and lease.in_flight() == 0 and lease.redelivered == 1
        return queue

    q = asyncio.run(run())
    assert q.redelivered == 1


def test_M03_T06_extra_put_is_noop_for_queued_or_leased_span():
    """Extra: putting a span that is queued or leased does not duplicate it."""

    async def run():
        q = AsyncioSpanQueue(maxsize=5)
        assert await q.put("x") and await q.put("x")
        assert q.size() == 1
        assert await q.get() == "x"
        assert await q.put("x") and q.size() == 0  # leased: no duplicate
        await q.ack("x")
        assert await q.put("x") and q.size() == 1  # after ack it may be sensed again

    asyncio.run(run())


def test_M03_T06_extra_queue_settings_from_config():
    """Extra: maxsize and visibility timeout come from config."""
    s = load_config(overrides={"queue": {"maxsize": 7, "visibility_timeout_s": 3.5}})
    q = AsyncioSpanQueue.from_settings(s)
    assert q.maxsize == 7 and q.visibility_timeout_s == 3.5
