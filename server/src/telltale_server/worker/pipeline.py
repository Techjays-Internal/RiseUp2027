"""The live sensing pipeline (M09-T01): queue → sensor context → engine → storage → events.

A dispatcher takes span IDs from the M03 span queue (leased, at-least-once) and routes each
to a worker by session (hash of ``session_id``), so one session is always sensed by the
same worker, in arrival order: the engine's per-session state (steps, loop history) is never
touched by two threads at once, while different sessions are sensed in parallel. Each
worker builds the ``SensorContext`` from storage (span, payload, endpoint, up to 50 prior
spans of the session, decide client), runs ``Engine.process`` in a thread, writes readings
and findings through ``StorageFindingSink`` and hands the finding changes to ``on_change``
(the SSE bus). The span is acked only after its results are committed.

Restart safety: on a clean stop, spans still queued or leased are marked
``sensing_pending`` so M03's ``PendingSweeper`` re-enqueues them after the next start. After
a crash, ``recover`` re-enqueues recently ingested spans that have no readings (re-sensing
is idempotent). The first span of a session seen by this process first replays the
session's earlier spans into the engine's session state (steps, actions), so step numbers
and loop detection continue where they left off.
"""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

import structlog

from telltale_core.models import PayloadRecord, SensorContext, SpanRecord
from telltale_sensors.engine import Engine
from telltale_server.api.views import span_from_row
from telltale_server.storage.duckdb_store import DuckDBStorage
from telltale_server.storage.queue import AsyncioSpanQueue
from telltale_server.worker.sink import FindingChange, StorageFindingSink, StorageHistory

log = structlog.get_logger(__name__)

WINDOW = 50  # prior spans handed to sensors (SensorContext.recent_spans max)


class Pipeline:
    def __init__(
        self,
        storage: DuckDBStorage,
        queue: AsyncioSpanQueue,
        engine: Engine,
        sink: StorageFindingSink,
        *,
        history: StorageHistory | None = None,
        decide: Any = None,
        workers: int = 2,
        on_change: Callable[[list[FindingChange]], None] | None = None,
        lane_size: int = 256,
        batch: int = 32,
    ) -> None:
        self.storage = storage
        self.queue = queue
        self.engine = engine
        self.sink = sink
        self.history = history
        self.decide = decide
        self.workers = workers
        self.on_change = on_change
        self.lane_size = lane_size
        self.batch = max(1, batch)
        self.stop_timeout_s = 10.0
        self._inflight: set[asyncio.Future[list[FindingChange]]] = set()
        self._lanes: list[asyncio.Queue[str]] = []
        self._tasks: list[asyncio.Task[None]] = []
        self._watermark: dict[str, tuple[datetime, str]] = {}
        self.processed = 0
        self.failed = 0

    # --- lifecycle -----------------------------------------------------------------------

    async def start(self) -> None:
        if self.workers <= 0 or self._tasks:
            return
        self._lanes = [asyncio.Queue(maxsize=self.lane_size) for _ in range(self.workers)]
        self._tasks.append(asyncio.create_task(self._dispatch(), name="telltale-dispatch"))
        for i, lane in enumerate(self._lanes):
            self._tasks.append(asyncio.create_task(self._work(lane), name=f"telltale-worker-{i}"))

    async def stop(self) -> None:
        """Stop workers; spans still queued, routed or leased become ``sensing_pending``."""
        for task in self._tasks:
            task.cancel()
        for task in self._tasks:
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await task
        self._tasks.clear()
        if self._inflight:
            await asyncio.wait(set(self._inflight), timeout=self.stop_timeout_s)
        left: list[str] = []
        while (span_id := self.queue.get_nowait()) is not None:
            left.append(span_id)
        # Leased (routed or in flight) but never acked. AsyncioSpanQueue has no public
        # accessor for lease IDs yet (requested from M03).
        left += list(getattr(self.queue, "_leases", {}))
        for lane in self._lanes:
            while not lane.empty():
                left.append(lane.get_nowait())
        left = sorted(set(left))
        if left:
            await asyncio.to_thread(self.storage.mark_sensing_pending, left)
            log.info("pipeline.pending_on_stop", spans=len(left))

    async def recover(self, window_s: float) -> int:
        """Re-enqueue spans ingested in the last ``window_s`` seconds that have no readings
        (they may have been lost from the in-memory queue by a crash)."""
        if window_s <= 0:
            return 0
        since = datetime.now(UTC) - timedelta(seconds=window_s)
        rows = await asyncio.to_thread(
            self.storage.query,
            "SELECT s.span_id FROM spans s WHERE s.ingested_at >= ? AND NOT s.sensing_pending "
            "AND NOT EXISTS (SELECT 1 FROM readings r WHERE r.span_id = s.span_id) "
            "ORDER BY s.ingested_at, s.span_id",
            [since],
        )
        ids = [r["span_id"] for r in rows]
        overflow: list[str] = []
        for i, span_id in enumerate(ids):
            if not await self.queue.put(span_id):
                overflow = ids[i:]
                break
        if overflow:
            await asyncio.to_thread(self.storage.mark_sensing_pending, overflow)
        if ids:
            log.info("pipeline.recovered", spans=len(ids))
        return len(ids)

    def routed(self) -> int:
        """Spans handed to worker lanes and not yet taken by a worker."""
        return sum(lane.qsize() for lane in self._lanes)

    # --- loops ---------------------------------------------------------------------------

    def _lane_for(self, session_id: str) -> asyncio.Queue[str]:
        h = int.from_bytes(hashlib.blake2b(session_id.encode(), digest_size=4).digest(), "big")
        return self._lanes[h % len(self._lanes)]

    async def _dispatch(self) -> None:
        while True:
            ids = [await self.queue.get()]
            while len(ids) < self.batch and (more := self.queue.get_nowait()) is not None:
                ids.append(more)
            marks = ", ".join("?" for _ in ids)
            try:
                rows = await asyncio.to_thread(
                    self.storage.query,
                    f"SELECT span_id, session_id FROM spans WHERE span_id IN ({marks})",
                    ids,
                )
            except Exception as exc:
                log.warning("pipeline.lookup_failed", spans=len(ids), error=str(exc))
                for span_id in ids:
                    await self.queue.nack(span_id)
                await asyncio.sleep(0.1)
                continue
            session_of = {r["span_id"]: r["session_id"] for r in rows}
            for span_id in ids:
                sid = session_of.get(span_id)
                if sid is None:  # span vanished (reset): nothing to sense
                    await self.queue.ack(span_id)
                else:
                    await self._lane_for(sid).put(span_id)

    async def _work(self, lane: asyncio.Queue[str]) -> None:
        while True:
            ids = [await lane.get()]
            while len(ids) < self.batch and not lane.empty():
                ids.append(lane.get_nowait())
            job = asyncio.ensure_future(asyncio.to_thread(self.sense_batch, ids))
            self._inflight.add(job)
            job.add_done_callback(self._inflight.discard)
            try:
                # Shielded: on stop the thread can't be interrupted; ``stop`` waits for it so
                # storage isn't closed under a running query.
                changes = await asyncio.shield(job)
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # storage failure: retry the spans later
                self.failed += len(ids)
                log.warning("pipeline.sense_failed", spans=len(ids), error=repr(exc)[:300])
                for span_id in ids:
                    await self.queue.nack(span_id)
                await asyncio.sleep(0.05)
                continue
            for span_id in ids:
                await self.queue.ack(span_id)
            self.processed += len(ids)
            if changes and self.on_change is not None:
                try:
                    self.on_change(changes)
                except Exception as exc:  # a broken listener must not stop sensing
                    log.warning("pipeline.on_change_failed", error=str(exc))

    # --- spans (worker thread) -----------------------------------------------------------

    def sense(self, span_id: str) -> list[FindingChange]:
        """Sense one stored span and commit its readings/findings. Synchronous."""
        return self.sense_batch([span_id])

    def sense_batch(self, span_ids: list[str]) -> list[FindingChange]:
        """Sense stored spans in the given order and commit all their readings/findings in
        one transaction. Synchronous; all reads are batched (a few statements per batch
        instead of several per span)."""
        marks = ", ".join("?" for _ in span_ids)
        rows = self.storage.query(f"SELECT * FROM spans WHERE span_id IN ({marks})", span_ids)
        by_id = {r["span_id"]: span_from_row(r) for r in rows}
        spans = [by_id[i] for i in dict.fromkeys(span_ids) if i in by_id]
        if not spans:
            return []
        payloads = self._payloads(sorted({s.payload_hash for s in spans if s.payload_hash}))
        endpoints = self.storage.get_endpoints({s.endpoint_id for s in spans if s.endpoint_id})
        windows = self._session_windows(spans)
        self.sink.discard()
        for span in spans:
            window = windows[span.session_id]
            key = (span.started_at, span.span_id)
            before = [w for w in window if (w.started_at, w.span_id) < key]
            self._replay_session(span, before)
            ctx = SensorContext(
                span=span,
                payload=payloads.get(span.payload_hash or ""),
                recent_spans=before[-WINDOW:],
                endpoint=endpoints.get(span.endpoint_id or ""),
                decide=self.decide,
            )
            if self.history is not None:
                self.history.exclude(span.session_id)
            self.engine.process(ctx)  # never raises; sensor errors become sensor_error readings
        return self.sink.flush()

    def _session_windows(self, spans: list[SpanRecord]) -> dict[str, list[SpanRecord]]:
        """Per session in the batch: its spans from ``WINDOW`` before the batch's first span
        of that session up to its last one, in time order (one statement for all)."""
        bounds: dict[str, list[tuple[datetime, str]]] = {}
        for s in spans:
            bounds.setdefault(s.session_id, []).append((s.started_at, s.span_id))
        values, params = [], []
        for sid, keys in bounds.items():
            (f_ts, f_id), (l_ts, l_id) = min(keys), max(keys)
            values.append("(?, ?::TIMESTAMPTZ, ?, ?::TIMESTAMPTZ, ?)")
            params += [sid, f_ts, f_id, l_ts, l_id]
        rows = self.storage.query(
            f"WITH b(session_id, f_ts, f_id, l_ts, l_id) AS (VALUES {', '.join(values)}), "
            "w AS (SELECT s.*, (s.started_at < b.f_ts OR (s.started_at = b.f_ts AND "
            "s.span_id < b.f_id)) AS before_ FROM spans s JOIN b ON s.session_id = b.session_id "
            "WHERE s.started_at < b.l_ts OR (s.started_at = b.l_ts AND s.span_id <= b.l_id)) "
            "SELECT * EXCLUDE (before_) FROM w QUALIFY NOT before_ OR row_number() OVER "
            "(PARTITION BY session_id, before_ ORDER BY started_at DESC, span_id DESC) <= ?",
            [*params, WINDOW],
        )
        out: dict[str, list[SpanRecord]] = {sid: [] for sid in bounds}
        for r in rows:
            out[r["session_id"]].append(span_from_row(r))
        for window in out.values():
            window.sort(key=lambda s: (s.started_at, s.span_id))
        return out

    def _replay_session(self, span: SpanRecord, before: list[SpanRecord]) -> None:
        """Feed the session's earlier spans (not yet seen by this engine) into its session
        state, in time order, so steps and action history match the stored session.

        ``before`` is the in-memory window of earlier spans; storage is queried only when
        the window may not reach back to what this engine has seen (first span of a session
        in this process, or more than ``WINDOW`` unseen earlier spans)."""
        sid = span.session_id
        mark = self._watermark.get(sid)
        key = (span.started_at, span.span_id)
        if mark is not None and mark >= key:
            return  # an earlier span arriving late: nothing before it is unseen
        reaches = mark is not None and (
            len(before) < WINDOW or (before[0].started_at, before[0].span_id) <= mark
        )
        if reaches:
            todo = [p for p in before if (p.started_at, p.span_id) > mark]  # type: ignore[operator]
        else:
            params: list[Any] = [sid, span.started_at, span.started_at, span.span_id]
            extra = ""
            if mark is not None:
                extra = " AND (started_at > ? OR (started_at = ? AND span_id > ?))"
                params += [mark[0], mark[0], mark[1]]
            rows = self.storage.query(
                "SELECT * FROM spans WHERE session_id = ? AND (started_at < ? OR "
                f"(started_at = ? AND span_id < ?)){extra} ORDER BY started_at, span_id",
                params,
            )
            todo = [span_from_row(r) for r in rows]
        if todo:
            payloads = self._payloads(sorted({p.payload_hash for p in todo if p.payload_hash}))
            stats = self.engine.session_stats
            for prior in todo:
                stats.observe(prior, payloads.get(prior.payload_hash or ""))
        self._watermark[sid] = key

    def _payloads(self, hashes: list[str]) -> dict[str, PayloadRecord]:
        if not hashes:
            return {}
        marks = ", ".join("?" for _ in hashes)
        rows = self.storage.query(f"SELECT * FROM payloads WHERE payload_hash IN ({marks})", hashes)
        return {r["payload_hash"]: PayloadRecord(**_payload_cols(r)) for r in rows}


def _payload_cols(row: dict[str, Any]) -> dict[str, Any]:
    return {k: row[k] for k in PayloadRecord.model_fields if k in row}
