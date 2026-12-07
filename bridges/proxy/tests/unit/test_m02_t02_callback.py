"""M02-T02 — Telltale callback (unit: LiteLLM-shaped kwargs, in-memory exporter)."""

from __future__ import annotations

import asyncio
import json
import socket
import statistics
import time
from datetime import datetime

import pytest
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import StatusCode

from telltale_core import schema
from telltale_core.canary import load_canaries
from telltale_core.patterns import hash8
from telltale_proxy.callback import TelltaleCallback

TRACE_ID = "4bf92f3577b34da6a3ce929d0e0e4736"
PARENT_ID = "00f067aa0ba902b7"


def _kwargs(
    *,
    headers: dict | None = None,
    prompt: str = "hello",
    call_id: str = "call-1",
    status: str = "success",
    usage: dict | None = None,
) -> dict:
    usage = usage or {
        "prompt_tokens": 420,
        "completion_tokens": 88,
        "cache_read_input_tokens": 30,
        "cache_creation_input_tokens": 12,
    }
    now = time.time()
    return {
        "litellm_call_id": call_id,
        "litellm_params": {"proxy_server_request": {"headers": headers or {}}},
        "standard_logging_object": {
            "litellm_call_id": call_id,
            "status": status,
            "custom_llm_provider": "anthropic",
            "model": "anthropic/claude-sonnet",
            "model_group": "claude-sonnet",
            "prompt_tokens": usage["prompt_tokens"],
            "completion_tokens": usage["completion_tokens"],
            "startTime": now - 0.25,
            "endTime": now,
            "messages": [{"role": "user", "content": prompt}],
            "response": {"model": "claude-sonnet", "choices": [{"message": {"content": "hi"}}]},
            "metadata": {"usage_object": usage},
            "error_str": None if status == "success" else "boom",
        },
    }


@pytest.fixture
def cb():
    exporter = InMemorySpanExporter()
    callback = TelltaleCallback(processor=SimpleSpanProcessor(exporter), mode="record")
    callback.exporter = exporter
    yield callback
    callback.shutdown()


def _spans(cb):
    assert cb.flush(5)
    return cb.exporter.get_finished_spans()


def _log(cb, kwargs, ok: bool = True) -> None:
    hook = cb.async_log_success_event if ok else cb.async_log_failure_event
    asyncio.run(hook(kwargs, None, datetime.now(), datetime.now()))


def test_M02_T02_G1_traceparent_shares_trace_id(cb) -> None:
    headers = {"traceparent": f"00-{TRACE_ID}-{PARENT_ID}-01"}
    _log(cb, _kwargs(headers=headers))
    (span,) = _spans(cb)
    assert format(span.context.trace_id, "032x") == TRACE_ID
    assert format(span.parent.span_id, "016x") == PARENT_ID


def test_M02_T02_G2_token_counts_match_usage(cb) -> None:
    _log(cb, _kwargs())
    (span,) = _spans(cb)
    a = span.attributes
    assert a[schema.GEN_AI_USAGE_INPUT_TOKENS] == 420
    assert a[schema.GEN_AI_USAGE_OUTPUT_TOKENS] == 88
    assert a[schema.TELLTALE_USAGE_CACHE_READ] == 30
    assert a[schema.TELLTALE_USAGE_CACHE_WRITE] == 12
    assert a[schema.GEN_AI_PROVIDER_NAME] == "anthropic"
    assert a[schema.GEN_AI_REQUEST_MODEL] == "claude-sonnet"
    assert a[schema.TELLTALE_CAPTURE_LAYER] == "L0"
    assert a[schema.TELLTALE_EVENT_TYPE] == "llm_call"
    assert span.status.status_code == StatusCode.OK
    latency_ms = (span.end_time - span.start_time) / 1e6
    assert 200 <= latency_ms <= 300  # latency = span duration from LiteLLM's timings


def test_M02_T02_G3_canary_key_redacted_in_span(cb) -> None:
    canary = load_canaries()["anthropic_key"]
    _log(cb, _kwargs(prompt=f"use key {canary} to deploy"))
    (span,) = _spans(cb)
    text = json.dumps(dict(span.attributes))
    assert canary not in text
    assert f"[SECRET:anthropic_key:{hash8(canary)}]" in span.attributes[schema.TELLTALE_INPUT]
    redactions = json.loads(span.attributes[schema.TELLTALE_REDACTIONS])
    assert redactions == [
        {"type": "anthropic_key", "field": "$.input[0].content", "hash": hash8(canary)}
    ]


def test_M02_T02_B2_no_headers_span_still_emitted_endpoint_unset(cb) -> None:
    _log(cb, _kwargs(headers={}))
    (span,) = _spans(cb)
    assert schema.TELLTALE_ENDPOINT_ID not in span.attributes
    assert schema.GEN_AI_CONVERSATION_ID not in span.attributes
    assert span.parent is None


def test_M02_T02_headers_endpoint_and_session(cb) -> None:
    """Extra: X-Telltale-Endpoint and X-Session-Id (any case) land on the span."""
    _log(cb, _kwargs(headers={"X-Telltale-Endpoint": "ep_77d0e1", "x-session-id": "t-demo"}))
    (span,) = _spans(cb)
    assert span.attributes[schema.TELLTALE_ENDPOINT_ID] == "ep_77d0e1"
    assert span.attributes[schema.GEN_AI_CONVERSATION_ID] == "t-demo"


def test_M02_T02_one_span_per_call_even_if_reported_twice(cb) -> None:
    """Extra: LiteLLM reporting one call via sync and async hooks still yields one span."""
    kwargs = _kwargs(call_id="dup")
    _log(cb, kwargs)
    cb.log_success_event(kwargs, None, datetime.now(), datetime.now())
    assert len(_spans(cb)) == 1


def test_M02_T02_failure_span_has_error_status(cb) -> None:
    """Extra: failed calls still produce a span, with ERROR status and the error type."""
    kwargs = _kwargs(status="failure")
    kwargs["exception"] = TimeoutError("upstream slow")
    _log(cb, kwargs, ok=False)
    (span,) = _spans(cb)
    assert span.status.status_code == StatusCode.ERROR
    assert span.attributes["error.type"] == "TimeoutError"


def test_M02_T02_replay_flag_in_replay_and_script_modes() -> None:
    """Extra: telltale.replay=true only when answers come from a cassette."""
    for mode, expected in (("replay", True), ("script", True), ("live", None), ("record", None)):
        exporter = InMemorySpanExporter()
        cb = TelltaleCallback(processor=SimpleSpanProcessor(exporter), mode=mode)
        _log(cb, _kwargs())
        cb.flush(5)
        (span,) = exporter.get_finished_spans()
        assert span.attributes.get(schema.TELLTALE_REPLAY) is expected
        cb.shutdown()


def test_M02_T02_broken_kwargs_never_raise(cb) -> None:
    """Extra: garbage from LiteLLM never raises into the proxy."""
    for bad in (None, {}, {"standard_logging_object": "nope"}, {"litellm_params": 5}):
        _log(cb, bad)
    cb.flush(5)


def test_M02_T02_large_payload_truncated(cb) -> None:
    """Extra: payloads are capped at sdk.payload_max_kb and flagged."""
    cb.payload_limit = 1024
    _log(cb, _kwargs(prompt="x" * 5000))
    (span,) = _spans(cb)
    assert len(span.attributes[schema.TELLTALE_INPUT].encode()) <= 1024
    assert span.attributes[schema.TELLTALE_TRUNCATED] is True


def _closed_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_M02_T02_B1_collector_down_hook_adds_under_20ms_p95() -> None:
    """Collector down: the request-path hook stays far below 20 ms p95, nothing raises."""
    cb = TelltaleCallback(mode="live", otlp_endpoint=f"http://127.0.0.1:{_closed_port()}")
    timings = []

    async def run() -> None:
        for i in range(300):
            kwargs = _kwargs(call_id=f"c{i}", prompt="p" * 2000)
            start = time.perf_counter()
            await cb.async_log_success_event(kwargs, None, datetime.now(), datetime.now())
            timings.append((time.perf_counter() - start) * 1000)

    asyncio.run(run())
    p95 = statistics.quantiles(timings, n=20)[18]
    assert p95 < 20, f"p95 {p95:.2f} ms"
    assert p95 < 2, f"hook should only enqueue; p95 {p95:.2f} ms"
    cb.flush(1)  # export fails in the background; must not raise


def test_M02_T02_replay_flag_follows_upstream_header() -> None:
    """Extra: after a runtime load, the upstream's x-telltale-replay header decides the flag."""
    exporter = InMemorySpanExporter()
    cb = TelltaleCallback(processor=SimpleSpanProcessor(exporter), mode="record")
    replayed = _kwargs(call_id="r1")
    replayed["response_headers"] = {"llm_provider-x-telltale-replay": "true"}
    live = _kwargs(call_id="r2")
    live["response_headers"] = {"content-type": "application/json"}
    _log(cb, replayed)
    _log(cb, live)
    cb.flush(5)
    flags = sorted(
        str(s.attributes.get(schema.TELLTALE_REPLAY)) for s in exporter.get_finished_spans()
    )
    assert flags == ["None", "True"]
    cb.shutdown()
