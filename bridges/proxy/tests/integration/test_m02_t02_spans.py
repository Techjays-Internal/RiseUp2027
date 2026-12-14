"""M02-T02 — L0 proxy spans from a real LiteLLM process, received by a fake OTLP collector."""

from __future__ import annotations

import json
import socket
import statistics
import time
import uuid

import pytest

from telltale_core import schema
from telltale_core.canary import load_canaries
from telltale_core.patterns import hash8
from telltale_proxy.mock_upstream import build_response
from telltale_proxy.testing import anthropic_body, openai_body

pytestmark = pytest.mark.integration
TRACE_ID = "4bf92f3577b34da6a3ce929d0e0e4736"


def _session() -> str:
    return f"it-{uuid.uuid4().hex[:10]}"


def _for_session(collector, session: str, n: int, timeout: float = 15.0) -> list[dict]:
    deadline = time.monotonic() + timeout
    found: list[dict] = []
    while time.monotonic() < deadline:
        found = [
            s
            for s in collector.spans
            if s["attributes"].get(schema.GEN_AI_CONVERSATION_ID) == session
        ]
        if len(found) >= n:
            break
        time.sleep(0.05)
    return found


def test_M02_T02_G1_traceparent_shares_trace_id(start_proxy, via_mock, collector) -> None:
    proxy = start_proxy("live", **via_mock)
    session = _session()
    resp = proxy.post(
        "/v1/messages",
        anthropic_body("traced call"),
        traceparent=f"00-{TRACE_ID}-00f067aa0ba902b7-01",
        **{"X-Session-Id": session, "X-Telltale-Endpoint": "ep_77d0e1"},
    )
    assert resp.status_code == 200
    (span,) = _for_session(collector, session, 1)
    assert span["trace_id"] == TRACE_ID
    assert span["parent_span_id"] == "00f067aa0ba902b7"
    assert span["attributes"][schema.TELLTALE_ENDPOINT_ID] == "ep_77d0e1"
    assert span["attributes"][schema.TELLTALE_CAPTURE_LAYER] == "L0"
    assert span["resource"]["service.name"] == "telltale-proxy"


def test_M02_T02_G2_token_counts_match_upstream_usage(start_proxy, via_mock, collector) -> None:
    proxy = start_proxy("live", **via_mock)
    session = _session()
    for path, body, fmt in (
        ("/v1/messages", anthropic_body("count my tokens please"), "anthropic"),
        ("/v1/chat/completions", openai_body("count openai", model="gpt-4o-mini"), "openai"),
    ):
        resp = proxy.post(path, body, **{"X-Session-Id": session})
        assert resp.status_code == 200
        expected = build_response(fmt, {**body, "stream": False})["usage"]
        spans = _for_session(collector, session, 1 if fmt == "anthropic" else 2)
        span = spans[-1]["attributes"]
        if fmt == "anthropic":
            assert span[schema.GEN_AI_USAGE_INPUT_TOKENS] == expected["input_tokens"]
            assert span[schema.GEN_AI_USAGE_OUTPUT_TOKENS] == expected["output_tokens"]
            assert span[schema.GEN_AI_PROVIDER_NAME] == "anthropic"
        else:
            assert span[schema.GEN_AI_USAGE_INPUT_TOKENS] == expected["prompt_tokens"]
            assert span[schema.GEN_AI_USAGE_OUTPUT_TOKENS] == expected["completion_tokens"]
            assert span[schema.GEN_AI_PROVIDER_NAME] == "openai"
        assert span[schema.TELLTALE_USAGE_CACHE_READ] == 0


def test_M02_T02_G3_canary_key_in_prompt_redacted(start_proxy, via_mock, collector) -> None:
    proxy = start_proxy("live", **via_mock)
    session = _session()
    canary = load_canaries()["aws_access_key"]
    resp = proxy.post(
        "/v1/chat/completions",
        openai_body(f"deploy with {canary}", model="gpt-4o-mini"),
        **{"X-Session-Id": session},
    )
    assert resp.status_code == 200
    (span,) = _for_session(collector, session, 1)
    dumped = json.dumps(span)
    assert canary not in dumped
    placeholder = f"[SECRET:aws_access_key:{hash8(canary)}]"
    assert placeholder in span["attributes"][schema.TELLTALE_INPUT]
    assert placeholder in span["attributes"][schema.TELLTALE_OUTPUT]  # mock echoes the prompt
    types = {r["type"] for r in json.loads(span["attributes"][schema.TELLTALE_REDACTIONS])}
    assert types == {"aws_access_key"}


def test_M02_T02_B2_no_telltale_headers_span_endpoint_unset(
    start_proxy, via_mock, collector
) -> None:
    proxy = start_proxy("live", **via_mock)
    marker = uuid.uuid4().hex
    resp = proxy.post("/v1/messages", anthropic_body(f"plain call {marker}"))
    assert resp.status_code == 200
    deadline = time.monotonic() + 15
    span = None
    while span is None and time.monotonic() < deadline:
        span = next(
            (
                s
                for s in collector.spans
                if marker in s["attributes"].get(schema.TELLTALE_INPUT, "")
            ),
            None,
        )
        time.sleep(0.05)
    assert span is not None
    assert schema.TELLTALE_ENDPOINT_ID not in span["attributes"]
    assert schema.GEN_AI_CONVERSATION_ID not in span["attributes"]
    assert span["parent_span_id"] == ""


def test_M02_T02_exactly_one_span_per_call(start_proxy, via_mock, collector) -> None:
    """Acceptance: every model call through the proxy yields exactly one L0 span —
    plain, streamed, both formats, and failed calls."""
    proxy = start_proxy("live", settings=via_mock["settings"], env={"OPENAI_API_KEY": "mock"})
    session = _session()
    h = {"X-Session-Id": session}
    calls = [
        proxy.post("/v1/chat/completions", openai_body("a", model="gpt-4o-mini"), **h),
        proxy.post("/v1/chat/completions", openai_body("b", model="gpt-4o-mini", stream=True), **h),
        proxy.post("/v1/messages", anthropic_body("c"), **h),  # no anthropic key → 401
    ]
    assert [c.status_code for c in calls] == [200, 200, 401]
    spans = _for_session(collector, session, 3)
    time.sleep(1.0)  # allow any duplicate to arrive
    spans = _for_session(collector, session, 3, timeout=0.1)
    assert len(spans) == 3
    assert sorted(s["status"] for s in spans) == [1, 1, 2]  # OK, OK, ERROR
    assert all(s["attributes"][schema.TELLTALE_CAPTURE_LAYER] == "L0" for s in spans)


def _closed_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _latencies(proxy, n: int, session: str) -> list[float]:
    out = []
    for i in range(n):
        start = time.perf_counter()
        resp = proxy.post("/v1/messages", anthropic_body("bench"), **{"X-Session-Id": session})
        out.append((time.perf_counter() - start) * 1000)
        assert resp.status_code == 200, (i, resp.text)
    return out


def test_M02_T02_B1_collector_down_response_returned_overhead_under_20ms(
    start_proxy, via_mock, tmp_path
) -> None:
    cassette = tmp_path / "bench.jsonl"
    recorder = start_proxy(
        "record", settings={**via_mock["settings"], "cassette": cassette}, env=via_mock["env"]
    )
    assert recorder.post("/v1/messages", anthropic_body("bench")).status_code == 200
    dead = f"http://127.0.0.1:{_closed_port()}"
    with_cb = start_proxy("replay", settings={"cassette": cassette}, collector_url=dead)
    without_cb = start_proxy("replay", settings={"cassette": cassette}, callbacks=False)
    for proxy in (with_cb, without_cb):
        _latencies(proxy, 10, "warmup")
    a, b = [], []
    for _ in range(4):  # interleave to cancel machine noise
        a += _latencies(with_cb, 20, "bench")
        b += _latencies(without_cb, 20, "bench")
    p95_a = statistics.quantiles(a, n=20)[18]
    p95_b = statistics.quantiles(b, n=20)[18]
    added = p95_a - p95_b
    print(f"p95 with callback (collector down) {p95_a:.1f} ms, without {p95_b:.1f} ms")
    assert added < 20, f"callback added {added:.1f} ms p95"
