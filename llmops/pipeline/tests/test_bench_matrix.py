"""bench_matrix.py against a local stub gateway (no network beyond localhost, no AWS, no model)."""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

import bench_matrix
from common import RESULTS


class Stub(BaseHTTPRequestHandler):
    """OpenAI-compatible stub: answers 'neutral'; the route 'limited' returns HTTP 429 on every 3rd call."""
    calls = {}
    lock = threading.Lock()

    def do_POST(self):  # noqa: N802 - http.server API
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        assert self.headers.get("Authorization") == "Bearer test-key"
        model = body["model"]
        with Stub.lock:
            Stub.calls[model] = Stub.calls.get(model, 0) + 1
            n = Stub.calls[model]
        if model == "limited" and n % 3 == 0:
            self.send_response(429)
            self.end_headers()
            return
        out = json.dumps({"choices": [{"message": {"content": "neutral"}}],
                          "usage": {"prompt_tokens": 40, "completion_tokens": 2}}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)

    def log_message(self, *args):
        pass


@pytest.fixture()
def stub_url():
    ThreadingHTTPServer.request_queue_size = 64  # the default backlog of 5 drops connections at 8 in parallel
    srv = ThreadingHTTPServer(("127.0.0.1", 0), Stub)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield f"http://127.0.0.1:{srv.server_address[1]}/v1"
    srv.shutdown()


def test_routes_come_from_the_gateway_config_without_fallback_aliases():
    routes = bench_matrix.gateway_routes(bench_matrix.GATEWAY_CONFIG.read_text())
    assert routes == ["finance-local", "nova-micro", "nova-pro", "qwen3-32b"]


def test_prompts_are_the_committed_golden_set():
    p = bench_matrix.load_prompts()
    assert len(p) == 50 and {g for _, g in p} == {"bearish", "bullish", "neutral"}


def test_level_counts_429_as_error_without_retry(stub_url):
    call = bench_matrix.Client(stub_url, "limited", "test-key")
    lvl = bench_matrix.run_level(call, [("a", "neutral"), ("b", "bearish")], concurrency=1, requests=9)
    assert lvl["errors"] == 3 and lvl["status_counts"] == {"200": 6, "429": 3}
    assert lvl["error_rate"] == pytest.approx(1 / 3, abs=1e-4)
    assert lvl["mean_input_tokens"] == 40 and lvl["p95_ms"] >= lvl["p50_ms"] > 0
    assert 0 < lvl["correct_rate"] < 1  # the stub always says neutral


def test_cost_per_1k():
    cost = {"self_hosted_usd_per_hour": 0.18, "self_hosted_model_only_usd_per_hour": 0.072}
    prices = {"nova-micro": {"input": 0.035, "output": 0.14}}
    hosted = bench_matrix.cost_per_1k("nova-micro", {"rps": 4, "mean_input_tokens": 100, "mean_output_tokens": 10}, prices, cost)
    assert hosted["hosted"] == pytest.approx((100 * 0.035 + 10 * 0.14) / 1e6 * 1000)
    local = bench_matrix.cost_per_1k("finance-local", {"rps": 2.0, "mean_input_tokens": 1, "mean_output_tokens": 1}, prices, cost)
    assert local["model_only"] == pytest.approx(0.072 / 7200 * 1000) and local["full_stack"] == pytest.approx(0.18 / 7200 * 1000)
    assert bench_matrix.cost_per_1k("unknown", {"rps": 1, "mean_input_tokens": 1}, prices, cost) == {"hosted": None}


def test_end_to_end_writes_one_table(stub_url, tmp_path, monkeypatch):
    monkeypatch.setenv("STUB_KEY", "test-key")
    monkeypatch.setattr("sys.argv", ["bench_matrix.py", "--base-url", stub_url, "--api-key-env", "STUB_KEY",
                                     "--routes", "finance-local,nova-micro,limited", "--levels", "1,8",
                                     "--requests", "12", "--label", "stub", "--results", str(tmp_path)])
    bench_matrix.main()
    out = json.loads((tmp_path / "bench-matrix-stub.json").read_text())
    assert list(out["routes"]) == ["finance-local", "nova-micro", "limited"]
    for d in out["routes"].values():
        assert [lvl["concurrency"] for lvl in d["levels"]] == [1, 8]
        assert all(lvl["requests"] == 12 for lvl in d["levels"])
    table = (tmp_path / "bench-matrix-stub.md").read_text()
    assert table.count("| 1 | ") == 3 and table.count("| 8 | ") == 3
    assert "model / $" in table and "429: " in table
    ok_routes = [d for r, d in out["routes"].items() if r != "limited"]
    assert all(lvl["errors"] == 0 for d in ok_routes for lvl in d["levels"])  # 8 in parallel, no dropped connections
    assert not (RESULTS / "bench-matrix-stub.json").exists()  # nothing written into the committed results


def test_level_reports_host_suspension(monkeypatch):
    """The wall clock jumps (the Mac slept) while perf_counter does not: the level is flagged, rps stays on active time."""
    clock = iter([1000.0, 1700.0])  # time.time(): start, end (700 s on the wall clock)
    perf = iter([10.0, 20.0])       # time.perf_counter(): 10 s of active time
    monkeypatch.setattr(bench_matrix.time, "time", lambda: next(clock))
    monkeypatch.setattr(bench_matrix.time, "perf_counter", lambda: next(perf))
    call = lambda prompt: {"status": 200, "latency_ms": 5.0, "answer": "neutral", "input_tokens": 1, "output_tokens": 1}  # noqa: E731
    lvl = bench_matrix.run_level(call, [("a", "neutral")], concurrency=1, requests=4)
    assert lvl["host_suspended"] is True and lvl["host_suspended_seconds"] == 690.0
    assert lvl["wall_seconds"] == 10.0 and lvl["rps"] == 0.4
