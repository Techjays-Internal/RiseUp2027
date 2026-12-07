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
