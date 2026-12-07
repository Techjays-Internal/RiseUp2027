"""M11-T04: Claude Code OTel (recorded export, scrubbed) → session tokens and cost.

Posts to M11's router mounted next to M03's real ingest router (uvicorn + DuckDB). The
recorded sample is a real ``claude -p`` export (v2.1.337, 3 API requests) with account
attributes removed and the session ID replaced (``cc-otel-1``).
"""

from __future__ import annotations

import copy
import gzip
import json
import urllib.error
import urllib.request
from pathlib import Path

import pytest
import yaml

from telltale_claude_code import otel

LOGS = "claude_code_otel_logs.json"
METRICS = "claude_code_otel_metrics.json"
SESSION = "cc-otel-1"
IN_TOKENS, OUT_TOKENS = 1185 + 2 + 2, 15 + 76 + 4
CACHE_TOKENS = (18436 + 27778) + (46214 + 138)
COST = 0.000126 + 0.00577816 + 0.00049194


def _load(h, name: str) -> dict:
    return json.loads((h.DATA / name).read_text(encoding="utf-8"))


def _post(url: str, body: bytes, ctype: str = "application/json", encoding: str | None = None):
    req = urllib.request.Request(url, data=body, method="POST")
    req.add_header("Content-Type", ctype)
    if encoding:
        req.add_header("Content-Encoding", encoding)
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()


def _post_doc(live, kind: str, doc: dict):
    return _post(f"{live.url}/ingest/claude-code/v1/{kind}", json.dumps(doc).encode())


def _session(live, sid: str = SESSION) -> dict:
    (row,) = live.storage.query("SELECT * FROM sessions WHERE session_id = ?", [sid])
    return row


def _with_session(doc: dict, sid: str) -> dict:
    doc = copy.deepcopy(doc)
    text = json.dumps(doc).replace(SESSION, sid)
    return json.loads(text)


def test_M11_T04_G1_recorded_otel_populates_session_tokens_and_cost(live_ingest, h):
    """Recorded Claude Code OTel → llm_call spans; session tokens and reported cost set."""
    status, body = _post_doc(live_ingest, "logs", _load(h, LOGS))
    assert status == 200, body
    reply = json.loads(body)
    assert reply["accepted"] == 3
    assert reply["skipped_events"]["claude_code.tool_result"] == 1
    spans = live_ingest.spans(SESSION)
    assert [s["event_type"] for s in spans] == ["llm_call"] * 3
    assert {s["model"] for s in spans} == {"claude-haiku-5-5"}
    assert {s["capture_layer"] for s in spans} == {"L4"}
    assert sorted(s["input_tokens"] for s in spans) == [2, 2, 1185]
    session = _session(live_ingest)
    assert (session["input_tokens"], session["output_tokens"]) == (IN_TOKENS, OUT_TOKENS)
    assert session["cache_tokens"] == CACHE_TOKENS
    assert session["calls"] == 3
    assert session["cost_usd"] == pytest.approx(COST, rel=1e-9)
    assert session["reported_cost_usd"] == pytest.approx(COST, rel=1e-9)
    # Metrics arriving afterwards don't override the per-request cost.
    status, _ = _post_doc(live_ingest, "metrics", _load(h, METRICS))
    assert status == 200
    assert _session(live_ingest)["cost_usd"] == pytest.approx(COST, rel=1e-9)


def test_M11_T04_G1b_hooks_and_otel_join_one_session(live_ingest, h, hook_payloads):
    """Extra: hook events + OTel for the same session → one session with tools and tokens."""
    _post(f"{live_ingest.url}/ingest/hook", json.dumps(hook_payloads).encode())
    assert _post_doc(live_ingest, "logs", _with_session(_load(h, LOGS), "cc-7f2a"))[0] == 200
    session = _session(live_ingest, "cc-7f2a")
    assert session["source"] == "claude_code.session_id"  # hooks came first
    assert session["output_tokens"] == OUT_TOKENS
    assert session["cost_usd"] == pytest.approx(COST, rel=1e-9)
    types = [s["event_type"] for s in live_ingest.spans("cc-7f2a")]
    assert types.count("llm_call") == 3 and "shell" in types
    assert {s["trace_id"] for s in live_ingest.spans("cc-7f2a")} == {otel.trace_id_for("cc-7f2a")}


def test_M11_T04_B1_otel_without_hooks_creates_otel_session(live_ingest, h):
    """OTel data for a session with no hook events → session with source claude_code.otel."""
    assert _post_doc(live_ingest, "logs", _with_session(_load(h, LOGS), "cc-solo"))[0] == 200
    session = _session(live_ingest, "cc-solo")
    assert session["source"] == "claude_code.otel"
    assert session["agent"] == "claude-code"
    assert session["input_tokens"] == IN_TOKENS


def test_M11_T04_redelivery_not_double_counted(live_ingest, h):
    """Extra: the same export delivered twice → same spans, same cost."""
    doc = _load(h, LOGS)
    _post_doc(live_ingest, "logs", doc)
    status, body = _post_doc(live_ingest, "logs", doc)
    assert status == 200 and json.loads(body)["duplicates"] == 3
    assert len(live_ingest.spans(SESSION)) == 3
    assert _session(live_ingest)["cost_usd"] == pytest.approx(COST, rel=1e-9)


def test_M11_T04_metrics_fallback_cost_when_no_api_request_events(live_ingest, h):
    """Extra: metrics only (logs exporter off) → session created, cost from cost.usage."""
    metrics = _with_session(_load(h, METRICS), "cc-metrics")
    status, _ = _post_doc(live_ingest, "metrics", metrics)
    assert status == 200
    session = _session(live_ingest, "cc-metrics")
    assert session["source"] == "claude_code.otel"
    assert session["cost_usd"] == pytest.approx(COST, rel=1e-6)
    _post_doc(live_ingest, "metrics", metrics)  # same delta points again: counted once
    assert _session(live_ingest, "cc-metrics")["cost_usd"] == pytest.approx(COST, rel=1e-6)


def test_M11_T04_metric_cost_cumulative_takes_latest():
    """Extra: cumulative cost points → latest value per series, not a sum."""

    def doc(value: float) -> dict:
        return {
            "resourceMetrics": [{"scopeMetrics": [{"metrics": [{
                "name": "claude_code.cost.usage",
                "sum": {"aggregationTemporality": 2, "isMonotonic": True, "dataPoints": [{
                    "attributes": [{"key": "session.id", "value": {"stringValue": "s"}}],
                    "startTimeUnixNano": "1", "timeUnixNano": str(int(value * 1000)),
                    "asDouble": value,
                }]},
            }]}]}]
        }  # fmt: skip

    mc = otel.MetricCost()
    for v in (0.1, 0.25, 0.4):
        mc.add(doc(v))
    assert mc.session_cost("s") == pytest.approx(0.4)


def test_M11_T04_protobuf_and_gzip_accepted(live_ingest, h):
    """Extra: protobuf (gzip) logs, as the collector's otlphttp exporter may send."""
    from google.protobuf.json_format import ParseDict
    from opentelemetry.proto.collector.logs.v1.logs_service_pb2 import ExportLogsServiceRequest

    msg = ParseDict(_with_session(_load(h, LOGS), "cc-proto"), ExportLogsServiceRequest())
    status, _ = _post(
        f"{live_ingest.url}/ingest/claude-code/v1/logs",
        gzip.compress(msg.SerializeToString()),
        "application/x-protobuf",
        "gzip",
    )
    assert status == 200
    session = _session(live_ingest, "cc-proto")
    assert session["output_tokens"] == OUT_TOKENS
    assert session["cost_usd"] == pytest.approx(COST, rel=1e-9)


def test_M11_T04_bad_input(live_ingest):
    """Extra: malformed JSON → 400, unknown content type → 415, nothing stored."""
    url = f"{live_ingest.url}/ingest/claude-code/v1/logs"
    assert _post(url, b"{not json")[0] == 400
    assert _post(url, b"x", "text/plain")[0] == 415
    assert _post(url, b"\x00\x01garbage", "application/x-protobuf")[0] == 400
    assert live_ingest.storage.query("SELECT count(*) AS n FROM spans")[0]["n"] == 0


def test_M11_T04_collector_routes_claude_code_logs_and_metrics(h):
    """Extra: the collector config has logs/metrics pipelines to the M11 router."""
    cfg = yaml.safe_load((h.REPO / "deploy" / "otel-collector.yaml").read_text())
    exporter = cfg["exporters"]["otlphttp/telltale-claude-code"]
    assert exporter["logs_endpoint"].endswith("/ingest/claude-code/v1/logs")
    assert exporter["metrics_endpoint"].endswith("/ingest/claude-code/v1/metrics")
    pipes = cfg["service"]["pipelines"]
    for signal in ("logs", "metrics"):
        assert "otlphttp/telltale-claude-code" in pipes[signal]["exporters"]
        assert pipes[signal]["receivers"] == ["otlp"]
    assert "otlphttp/telltale" in pipes["traces"]["exporters"]  # traces unchanged


def test_M11_T04_fixture_has_no_account_data(h):
    """Extra: the recorded sample carries no account/user attributes."""
    for name in (LOGS, METRICS):
        text = (h.DATA / name).read_text()
        for key in ("user.email", "user.id", "organization.id", "user.account_uuid"):
            assert key not in text, (name, key)
    assert Path(h.DATA / LOGS).stat().st_size < 50_000
