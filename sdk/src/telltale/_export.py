"""Bounded, non-blocking export.

``BoundedExportProcessor`` is the last span processor. ``on_end`` only appends the span to
a bounded deque (drops and counts when full), so the host thread never waits on I/O. A
daemon worker thread transforms spans (normalise, redact, truncate: see ``_redact``) and
exports them in batches. Export failures (e.g. unreachable collector) count as drops.
"""

from __future__ import annotations

import base64
import contextlib
import json
import threading
import time
from collections import deque
from collections.abc import Callable, Sequence
from pathlib import Path

from opentelemetry.context import Context
from opentelemetry.sdk.trace import ReadableSpan, Span, SpanProcessor
from opentelemetry.sdk.trace.export import SpanExporter, SpanExportResult

from telltale._dedup import SUPPRESS_ATTR
from telltale._log import log_once

Transform = Callable[[ReadableSpan, int], ReadableSpan]

_GIL_SLICE_S = 0.0003
_GIL_PAUSE_S = 0.0001


class BoundedExportProcessor(SpanProcessor):
    def __init__(
        self,
        exporter: SpanExporter,
        transform: Transform | None = None,
        *,
        max_queue: int = 2048,
        batch_size: int = 512,
        interval_s: float = 0.5,
        flush_timeout_s: float = 2.0,
    ) -> None:
        self.exporter = exporter
        self._transform = transform
        self._max_queue = max_queue
        self._batch_size = batch_size
        self._interval = interval_s
        self._flush_timeout = flush_timeout_s
        self._queue: deque[ReadableSpan] = deque()
        self._dropped = 0
        self._exported = 0
        self._count_lock = threading.Lock()
        self._export_lock = threading.Lock()
        self._wake = threading.Event()
        self._idle = threading.Event()
        self._idle.set()
        self._stopped = False
        self._worker = threading.Thread(target=self._run, name="telltale-export", daemon=True)
        self._worker.start()

    # --- counters ---------------------------------------------------------------------
    @property
    def dropped(self) -> int:
        return self._dropped

    @property
    def exported(self) -> int:
        return self._exported

    def _drop(self, n: int) -> None:
        with self._count_lock:
            self._dropped += n

    # --- SpanProcessor ----------------------------------------------------------------
    def on_start(self, span: Span, parent_context: Context | None = None) -> None:
        return None

    def on_end(self, span: ReadableSpan) -> None:
        if self._stopped:
            return
        if span.attributes and span.attributes.get(SUPPRESS_ATTR):
            return  # duplicate of a framework span (see _dedup); not a drop
        if len(self._queue) >= self._max_queue:
            self._drop(1)
            return
        self._queue.append(span)
        if len(self._queue) >= self._batch_size:
            self._wake.set()

    def force_flush(self, timeout_millis: int = 30000) -> bool:
        deadline = time.monotonic() + timeout_millis / 1000
        while time.monotonic() < deadline:
            self._idle.clear()
            self._wake.set()
            if not self._idle.wait(max(0.0, deadline - time.monotonic())):
                return False
            if not self._queue:
                return True
        return not self._queue

    def shutdown(self) -> None:
        if self._stopped:
            return
        self.force_flush(int(self._flush_timeout * 1000))
        self._stopped = True
        self._wake.set()
        with contextlib.suppress(Exception):
            self.exporter.shutdown()
        remaining = len(self._queue)
        if remaining:
            self._queue.clear()
            self._drop(remaining)

    # --- worker -----------------------------------------------------------------------
    def _run(self) -> None:
        while not self._stopped:
            self._wake.wait(self._interval)
            self._wake.clear()
            try:
                while self._queue and not self._stopped:
                    self._export_batch()
            except Exception as exc:  # never let the worker die
                log_once("error", "export-worker", "telltale export worker error", error=repr(exc))
            self._idle.set()

    def _export_batch(self) -> None:
        with self._export_lock:
            batch: list[ReadableSpan] = []
            slice_start = time.perf_counter()
            while self._queue and len(batch) < self._batch_size:
                span = self._queue.popleft()
                if self._transform is not None:
                    try:
                        span = self._transform(span, self._dropped)
                    except Exception as exc:
                        self._drop(1)
                        log_once(
                            "error", "transform", "telltale span transform failed", error=repr(exc)
                        )
                        continue
                    # Hand the GIL back to the host every ~0.3 ms of work. A real sleep (not
                    # sleep(0)) is needed: otherwise this thread re-takes the GIL at once and
                    # the host waits for the 5 ms switch interval.
                    if time.perf_counter() - slice_start > _GIL_SLICE_S:
                        time.sleep(_GIL_PAUSE_S)
                        slice_start = time.perf_counter()
                batch.append(span)
            if not batch:
                return
            try:
                result = self.exporter.export(batch)
            except Exception as exc:
                result = SpanExportResult.FAILURE
                log_once("warning", "export-exc", "telltale export failed", error=repr(exc))
            if result is SpanExportResult.SUCCESS:
                with self._count_lock:
                    self._exported += len(batch)
            else:
                self._drop(len(batch))
                log_once("warning", "export-fail", "telltale export failed; spans dropped")


# --- file exporter ------------------------------------------------------------------------


def _hex(b64: str) -> str:
    return base64.b64decode(b64).hex()


def otlp_json(spans: Sequence[ReadableSpan]) -> dict:
    """Encode spans as an OTLP/JSON ``ExportTraceServiceRequest`` (hex trace/span IDs)."""
    from google.protobuf.json_format import MessageToDict
    from opentelemetry.exporter.otlp.proto.common.trace_encoder import encode_spans

    data = MessageToDict(encode_spans(spans))
    for rs in data.get("resourceSpans", []):
        for ss in rs.get("scopeSpans", []):
            for s in ss.get("spans", []):
                for key in ("traceId", "spanId", "parentSpanId"):
                    if s.get(key):
                        s[key] = _hex(s[key])
    return data


class FileSpanExporter(SpanExporter):
    """Appends one OTLP/JSON request per batch to a JSON-lines file (collector file format)."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self._lock = threading.Lock()

    def export(self, spans: Sequence[ReadableSpan]) -> SpanExportResult:
        try:
            line = json.dumps(otlp_json(spans), ensure_ascii=False)
            with self._lock:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                with self.path.open("a", encoding="utf-8") as fh:
                    fh.write(line + "\n")
            return SpanExportResult.SUCCESS
        except Exception as exc:
            log_once("warning", "file-export", "telltale file export failed", error=repr(exc))
            return SpanExportResult.FAILURE

    def shutdown(self) -> None:
        return None


class NullExporter(SpanExporter):
    """Discards spans (``sdk.exporter: none``); counts nothing as dropped."""

    def export(self, spans: Sequence[ReadableSpan]) -> SpanExportResult:
        return SpanExportResult.SUCCESS

    def shutdown(self) -> None:
        return None
