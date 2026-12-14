"""M01-T01: init() and tracer setup."""

from __future__ import annotations

import logging
import time
from collections.abc import Sequence

import pytest
from opentelemetry import trace
from opentelemetry.sdk.trace import ReadableSpan, TracerProvider
from opentelemetry.sdk.trace.export import SpanExporter, SpanExportResult

import telltale
from telltale import _state
from telltale.testing import CollectorStub, GcPauses, finished_spans, percentile

pytestmark = pytest.mark.unit


def test_M01_T01_G1_manual_span_reaches_exporter_with_service_name(exporter) -> None:
    assert telltale.init(service="svc-g1", manifest=None, exporter=exporter) is True
    with trace.get_tracer("host").start_as_current_span("manual"):
        pass
    spans = finished_spans(exporter)
    assert [s.name for s in spans] == ["manual"]
    assert spans[0].resource.attributes["service.name"] == "svc-g1"


def test_M01_T01_G2_second_init_creates_one_provider(exporter, caplog) -> None:
    caplog.set_level(logging.DEBUG, logger="telltale")
    assert telltale.init(service="a", manifest=None, exporter=exporter)
    provider = trace.get_tracer_provider()
    runtime = _state.runtime
    processors = provider._active_span_processor._span_processors
    assert telltale.init(service="b", manifest=None, exporter=exporter)
    assert trace.get_tracer_provider() is provider
    assert _state.runtime is runtime
    assert provider._active_span_processor._span_processors == processors  # nothing added
    assert any("called again" in r.getMessage() for r in caplog.records)


def test_M01_T01_G3_otlp_endpoint_env_is_respected(monkeypatch) -> None:
    with CollectorStub() as stub:
        monkeypatch.setenv("OTEL_EXPORTER_OTLP_ENDPOINT", stub.url)
        assert telltale.init(service="svc-g3", manifest=None)
        assert telltale.status()["endpoint"] == stub.url + "/v1/traces"
        with trace.get_tracer("host").start_as_current_span("to-collector"):
            pass
        assert telltale.flush(5)
        assert stub.requests, "collector stub received nothing"
        path, headers, body = stub.requests[0]
        assert path == "/v1/traces"
        assert b"to-collector" in body


def test_M01_T01_B1_disabled_installs_no_provider(monkeypatch, exporter) -> None:
    monkeypatch.setenv("TELLTALE_ENABLED", "false")
    assert telltale.init(service="off", manifest=None, exporter=exporter) is False
    assert not isinstance(trace.get_tracer_provider(), TracerProvider)
    assert _state.runtime is None
    with trace.get_tracer("host").start_as_current_span("ignored"):
        pass

    @telltale.capture(kind="tool")
    def tool() -> int:
        return 1

    assert tool() == 1
    assert exporter.get_finished_spans() == ()


def test_M01_T01_B2_unreachable_collector_drops_and_counts(monkeypatch) -> None:
    monkeypatch.setenv("OTEL_EXPORTER_OTLP_TIMEOUT", "1")
    assert telltale.init(service="svc-b2", manifest=None, endpoint="http://127.0.0.1:9")

    @telltale.capture(kind="tool")
    def work(x: int) -> int:
        return x * 2

    t0 = time.perf_counter()
    results = [work(i) for i in range(50)]
    elapsed = time.perf_counter() - t0
    assert results == [i * 2 for i in range(50)]
    assert elapsed < 0.5, f"host blocked for {elapsed:.3f}s"
    telltale.flush(10)
    assert telltale.dropped_spans() >= 50


def test_M01_T01_B3_corrupt_manifest_disables_sdk(tmp_path, caplog, exporter) -> None:
    caplog.set_level(logging.ERROR, logger="telltale")
    bad = tmp_path / "telltale.yaml"
    bad.write_text("version: 1\nrepo: [unclosed\n  endpoints: {{{")
    assert telltale.init(service="svc", manifest=bad, exporter=exporter) is False
    assert telltale.init(service="svc", manifest=bad, exporter=exporter) is False
    errors = [r for r in caplog.records if "invalid manifest" in r.getMessage()]
    assert len(errors) == 1
    assert _state.active is False

    @telltale.capture(kind="tool")
    def host() -> str:
        return "still running"

    assert host() == "still running"
    assert exporter.get_finished_spans() == ()


class _SlowExporter(SpanExporter):
    """A collector that takes 50 ms per batch, so a burst fills the queue."""

    def __init__(self) -> None:
        self.count = 0

    def export(self, spans: Sequence[ReadableSpan]) -> SpanExportResult:
        time.sleep(0.05)
        self.count += len(spans)
        return SpanExportResult.SUCCESS

    def shutdown(self) -> None:
        return None


def test_M01_T01_B4_queue_full_burst_never_blocks_host(exporter) -> None:
    """10,000-span burst into a slow collector; host cost per span < 1 ms.

    Per DECISIONS.md D-09: asserts p99.9 over samples that don't overlap a CPython GC pause;
    the true worst case and GC pauses are measured and printed.
    """
    slow = _SlowExporter()
    assert telltale.init(service="burst", manifest=None, exporter=slow)
    tracer = trace.get_tracer("host")
    samples: list[tuple[float, float, float]] = []
    with GcPauses() as gcp:
        for i in range(10_000):
            t0 = time.perf_counter()
            with tracer.start_as_current_span("burst") as s:
                s.set_attribute("i", i)
            t1 = time.perf_counter()
            samples.append((t1 - t0, t0, t1))
    clean = [d for d, t0, t1 in samples if not gcp.overlaps(t0, t1)]
    worst = max(d for d, _, _ in samples)
    p999 = percentile(clean, 0.999)
    print(
        f"B4: p99.9 (GC-excluded) {p999 * 1e3:.3f} ms, worst non-GC {max(clean) * 1e3:.3f} ms, "
        f"worst incl. GC {worst * 1e3:.3f} ms, GC pauses {len(gcp.pauses)} "
        f"(max {gcp.max_pause * 1e3:.2f} ms), excluded samples {len(samples) - len(clean)}"
    )
    assert telltale.dropped_spans() > 0, "queue never filled"
    assert len(clean) >= 9_000, "too many samples overlapped GC"
    assert p999 < 0.001, f"p99.9 (GC-excluded) {p999 * 1e3:.3f} ms"


def test_M01_T01_extra_init_never_raises_on_bad_config(monkeypatch, exporter) -> None:
    monkeypatch.setenv("TELLTALE_PAYLOAD_MAX_KB", "not-a-number")
    assert telltale.init(service="svc", manifest=None, exporter=exporter) is False
    assert _state.active is False
