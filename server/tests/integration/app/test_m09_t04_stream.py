"""M09-T04: the SSE stream on a real uvicorn server (``LiveServer``): finding events in
order, slow clients dropped without delaying others, resume with ``Last-Event-ID``."""

from __future__ import annotations

import threading
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import httpx
import pytest

from telltale_core.contract import validator_for
from telltale_server.app import create_app
from telltale_server.app.testing import (
    OTLP_FIXTURES,
    LiveServer,
    down_decide_client,
    fixture_route,
    read_sse,
    settings_for,
    stream,
    wait_for,
    with_raw_canaries,
)

STREAM_EVENT = validator_for({"$ref": "#/components/schemas/StreamEvent"})


def _live(tmp_path: Path, **server: Any) -> LiveServer:
    s = settings_for(tmp_path / "sse.duckdb", **server)
    return LiveServer(create_app(s, decide=down_decide_client(s)))


@pytest.fixture()
def live(tmp_path: Path) -> Iterator[LiveServer]:
    with _live(tmp_path, sse_heartbeat_s=0.5) as srv:
        yield srv


def _collect(
    url: str,
    out: list[dict[str, Any]],
    until: int,
    *,
    last_event_id: int | None = None,
    query: bool = False,
    ready: threading.Event | None = None,
    types: tuple[str, ...] = ("finding.new", "finding.updated", "scan.progress", "demo.step"),
) -> None:
    """Read frames into ``out`` until ``until`` non-heartbeat events arrived."""
    with stream(url, last_event_id, timeout=20, query=query) as resp:
        assert resp.status_code == 200
        assert resp.headers["content-type"].startswith("text/event-stream")
        if ready is not None:
            ready.set()
        for frame in read_sse(resp.iter_lines()):
            if frame["data"]["type"] in types:
                out.append(frame)
                if len(out) >= until:
                    return


def _start_reader(url: str, out: list[dict[str, Any]], until: int, **kw: Any) -> threading.Thread:
    ready = threading.Event()
    t = threading.Thread(
        target=_collect, args=(url, out, until), kwargs={"ready": ready, **kw}, daemon=True
    )
    t.start()
    assert ready.wait(10)
    return t


def _wait_subscribers(srv: LiveServer, n: int) -> None:
    wait_for(lambda: srv.app.state.rt.bus.subscribers() >= n, timeout=5)


def _publish(
    srv: LiveServer, count: int, detail: str = "x", job: str = "job1", pace_s: float = 0.0
) -> None:
    rt = srv.app.state.rt
    for i in range(count):
        rt.publish_threadsafe("demo.step", job_id=job, step=f"s{i}", status="done", detail=detail)
        if pace_s:
            time.sleep(pace_s)


def test_M09_T04_G1_ingest_produces_finding_new_events_in_order(live: LiveServer) -> None:
    """M09-T04-G1: ingesting fixtures produces ``finding.new`` events, in order (seq and SSE
    ``id`` strictly increasing, steps in session order), each a valid ``StreamEvent``."""
    expected_new = 0
    bodies = []
    for name in ("secret_leak.json", "destructive.json", "loop.json"):
        route, body = fixture_route(OTLP_FIXTURES / name)
        bodies.append((route, with_raw_canaries(body)))
        expected_new += {"secret_leak.json": 1, "destructive.json": 1, "loop.json": 1}[name]
    got: list[dict[str, Any]] = []
    reader = _start_reader(live.url, got, expected_new, types=("finding.new",))
    _wait_subscribers(live, 1)
    t0 = time.monotonic()
    with httpx.Client(base_url=live.url, timeout=10) as http:
        for route, body in bodies:
            assert http.post(route, json=body).status_code in (200, 202)
    reader.join(10)
    elapsed = time.monotonic() - t0
    assert len(got) == expected_new, got
    assert elapsed < 5, f"ingest → SSE took {elapsed:.2f}s"
    seqs = [f["data"]["seq"] for f in got]
    assert seqs == sorted(seqs) and len(set(seqs)) == len(seqs)
    assert [int(f["id"]) for f in got] == seqs
    for f in got:
        assert f["event"] == f["data"]["type"] == "finding.new"
        errors = list(STREAM_EVENT.iter_errors(f["data"]))
        assert not errors, errors[0].message
    labels = {f["data"]["finding"]["label"] for f in got}
    assert {"secret.aws_access_key", "loop.repeat"} <= labels
    assert any(lab.startswith("destructive.") for lab in labels)
    stored = {
        r["finding_id"] for r in live.app.state.rt.storage.query("SELECT finding_id FROM findings")
    }
    assert {f["data"]["finding"]["finding_id"] for f in got} <= stored


def test_M09_T04_heartbeats_when_idle(live: LiveServer) -> None:
    """M09-T04 (extra): an idle stream gets heartbeat frames (no ``id``) that match the
    contract."""
    with stream(live.url, timeout=10) as resp:
        frames = read_sse(resp.iter_lines())
        frame = next(frames)
    assert frame["event"] == "heartbeat" and "id" not in frame
    assert not list(STREAM_EVENT.iter_errors(frame["data"]))


def test_M09_T04_B1_slow_client_does_not_delay_fast_client(tmp_path: Path) -> None:
    """M09-T04-B1: a client that stops reading is dropped once its bounded buffer fills;
    a fast client still gets every event promptly."""
    count, detail = 400, "y" * 16_000  # ~6.4 MB: more than the socket buffers can absorb
    with _live(tmp_path, sse_client_buffer=16, sse_heartbeat_s=30) as srv:
        rt = srv.app.state.rt
        slow_client = httpx.Client(timeout=httpx.Timeout(30, read=30))
        slow_cm = slow_client.stream("GET", srv.url + "/api/stream")
        slow = slow_cm.__enter__()  # opened, never read
        try:
            _wait_subscribers(srv, 1)
            fast: list[dict[str, Any]] = []
            reader = _start_reader(srv.url, fast, count, types=("demo.step",))
            _wait_subscribers(srv, 2)
            t0 = time.monotonic()
            _publish(srv, count, detail, pace_s=0.002)  # a steady stream, not one burst
            reader.join(20)
            took = time.monotonic() - t0
            assert len(fast) == count, len(fast)
            assert [f["data"]["step"] for f in fast] == [f"s{i}" for i in range(count)]
            assert took < 10, f"fast client took {took:.2f}s"
            wait_for(lambda: rt.bus.dropped_clients >= 1, timeout=5)
            assert rt.bus.dropped_clients == 1  # only the slow one
        finally:
            slow_cm.__exit__(None, None, None)
            slow_client.close()
        assert slow.status_code == 200


@pytest.mark.parametrize("query", [False, True], ids=["header", "query"])
def test_M09_T04_B2_reconnect_with_last_event_id_resumes_without_duplicates(
    live: LiveServer, query: bool
) -> None:
    """M09-T04-B2: reconnecting with ``Last-Event-ID`` (header, or the ``last_event_id``
    query parameter) replays exactly the events after it: no duplicates, no gaps."""
    first: list[dict[str, Any]] = []
    reader = _start_reader(live.url, first, 5, types=("demo.step",))
    _wait_subscribers(live, 1)
    _publish(live, 5, job="a")
    reader.join(10)
    assert len(first) == 5
    last_id = int(first[-1]["id"])
    wait_for(lambda: live.app.state.rt.bus.subscribers() == 0, timeout=5)
    _publish(live, 7, job="b")  # published while disconnected
    wait_for(lambda: len(live.app.state.rt.bus.recent("demo.step")) >= 12, timeout=5)
    second: list[dict[str, Any]] = []
    reader = _start_reader(
        live.url, second, 10, types=("demo.step",), last_event_id=last_id, query=query
    )
    _publish(live, 3, job="c")  # live events after the resume
    reader.join(10)
    ids = [int(f["id"]) for f in second]
    assert ids == list(range(last_id + 1, last_id + 11)), ids
    assert not set(ids) & {int(f["id"]) for f in first}
    assert [f["data"]["job_id"] for f in second] == ["b"] * 7 + ["c"] * 3


def test_M09_T04_unknown_last_event_id_starts_live(live: LiveServer) -> None:
    """M09-T04 (extra): a garbage ``Last-Event-ID`` is ignored (live events only)."""
    _publish(live, 3, job="old")
    wait_for(lambda: len(live.app.state.rt.bus.recent("demo.step")) >= 3, timeout=5)
    got: list[dict[str, Any]] = []
    with (
        httpx.Client(timeout=10) as http,
        http.stream(
            "GET", live.url + "/api/stream", headers={"Last-Event-ID": "not-a-number"}
        ) as resp,
    ):
        _wait_subscribers(live, 1)
        _publish(live, 1, job="new")
        for frame in read_sse(resp.iter_lines()):
            if frame["data"]["type"] == "demo.step":
                got.append(frame)
                break
    assert got[0]["data"]["job_id"] == "new"
