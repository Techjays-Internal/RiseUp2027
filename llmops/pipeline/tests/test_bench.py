import itertools
import threading

import pytest

import bench
import bench_report


class FakeClient:
    """Returns latencies from a fixed cycle; every `fail_every`-th call raises (counted as an error)."""

    def __init__(self, latencies, fail_every=0):
        self.lat, self.fail_every, self.n, self.lock = itertools.cycle(latencies), fail_every, 0, threading.Lock()

    def __call__(self, messages):
        with self.lock:
            self.n += 1
            if self.fail_every and self.n % self.fail_every == 0:
                raise RuntimeError("boom")
            return {"latency_ms": next(self.lat)}


def test_run_level_aggregates_latency_and_errors():
    r = bench.run_level(FakeClient([100.0, 200.0, 300.0, 400.0], fail_every=5), ["a", "b"], concurrency=1, requests=10)
    assert r["requests"] == 10 and r["errors"] == 2 and r["error_rate"] == 0.2
    assert r["concurrency"] == 1
    assert r["p50_ms"] == pytest.approx(250.0)
    assert r["max_ms"] == 400.0
    assert r["rps"] > 0 and r["ended_at"] >= r["started_at"]


def test_run_level_all_errors():
    r = bench.run_level(FakeClient([1.0], fail_every=1), ["a"], concurrency=4, requests=8)
    assert r["errors"] == 8 and r["rps"] == 0 and r["max_ms"] is None


def level(c, rps, server=None, shared=False):
    lvl = {"concurrency": c, "requests": 100, "errors": 0, "rps": rps, "p50_ms": 1000.0, "p95_ms": 2000.0,
           "started_at": 0.0, "ended_at": 60.0, "server_minutes_used": 0 if shared else 1, "server_minutes_total": 1}
    if server:
        lvl.update(server_p50_ms=server, server_p95_ms=server * 2, server_shared_minute=False)
    if shared:
        lvl.update(server_p50_ms=None, server_p95_ms=None, model_cpu_max_pct=None, server_shared_minute=True)
    return lvl


def test_bench_report_marks_shared_windows_and_summarises():
    b = {"label": "x", "routes": {"finance-local": {"levels": [level(1, 0.6, server=900.0), level(16, 3.3, shared=True)]},
                                  "nova-micro": {"levels": [level(1, 1.3, server=250.0), level(16, 13.7, shared=True)]}}}
    md = bench_report.build([b], tz="UTC", tz_label="UTC", notes=["n1"])
    assert "| finance-local | 16 | 100 | 0 | 3.3 | 1000 / 2000 | — / — | 0 of 1 | — |" in md
    assert "900.0 / 1800.0" in md
    assert "peaks at 3.3 requests/s" in md and "13.7 requests/s" in md and "0 errors in 400 requests" in md
    assert "Limitation:" in md and "Note: n1" in md


class SlowClient:
    """Each call takes `delay` seconds of a fake clock (no real waiting)."""

    def __init__(self, delay):
        self.delay, self.lock, self.t = delay, threading.Lock(), 0.0

    def clock(self):
        with self.lock:
            return self.t

    def __call__(self, messages):
        with self.lock:
            self.t += self.delay
        return {"latency_ms": self.delay * 1000}


def test_max_seconds_stops_a_large_request_count():
    # 12 Dec 2026 drill 2: --min-seconds 480 with 5000 requests ran 21 min. The time bound wins.
    c = SlowClient(1.0)
    r = bench.run_level(c, ["a"], concurrency=1, requests=5000, min_seconds=8, max_seconds=8, clock=c.clock)
    assert r["requests"] == 8 and c.t <= 9


def test_min_seconds_keeps_sending_past_the_count():
    c = SlowClient(1.0)
    r = bench.run_level(c, ["a", "b"], concurrency=1, requests=2, min_seconds=5, clock=c.clock)
    assert r["requests"] == 5 and r["errors"] == 0


def test_without_bounds_the_count_decides():
    c = SlowClient(1.0)
    assert bench.run_level(c, ["a"], concurrency=4, requests=7, clock=c.clock)["requests"] == 7


def test_level_bounds_default_max_to_min():
    assert bench.level_bounds(480, 0) == (480, 480)
    assert bench.level_bounds(60, 120) == (60, 120)
    assert bench.level_bounds(0, 0) == (0, 0)
    with pytest.raises(SystemExit):
        bench.level_bounds(120, 60)


def test_single_attempt_does_not_retry(monkeypatch):
    # PERF-07: a failed request is one error, not five hidden retries.
    import urllib.error

    calls = []

    def fail(req, timeout):
        calls.append(req)
        raise urllib.error.HTTPError(req.full_url, 429, "Too Many Requests", {}, None)

    monkeypatch.setattr(bench.urllib.request, "urlopen", fail)
    c = bench.SingleAttempt("http://127.0.0.1:4000/v1", "nova-micro", 5, None, {})
    with pytest.raises(urllib.error.HTTPError):
        c([{"role": "user", "content": "x"}])
    assert len(calls) == 1
    r = bench.run_level(c, ["a"], concurrency=2, requests=6)
    assert r["errors"] == 6 and len(calls) == 7


def test_single_attempt_returns_latency_and_tokens(monkeypatch):
    import io
    import json

    class Resp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    body = {"choices": [{"message": {"content": "bullish"}}], "usage": {"prompt_tokens": 40, "completion_tokens": 1}}
    monkeypatch.setattr(bench.urllib.request, "urlopen", lambda req, timeout: Resp(json.dumps(body).encode()))
    r = bench.SingleAttempt("http://127.0.0.1:4000/v1", "nova-micro", 5, "k", {})([{"role": "user", "content": "x"}])
    assert r["answer"] == "bullish" and r["input_tokens"] == 40 and r["latency_ms"] >= 0


def test_public_host_redacts_non_local_endpoints():
    assert bench.public_host("http://localhost:4000/v1") == "localhost:4000"
    assert bench.public_host("http://127.0.0.1:4000/v1") == "127.0.0.1:4000"
    assert bench.public_host("http://my-alb-123.us-east-1.elb.amazonaws.com/v1") == "<alb-dns>"
