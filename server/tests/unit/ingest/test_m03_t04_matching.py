"""M03-T04 — Proxy <-> SDK span matching and coverage."""

from __future__ import annotations

import json

import yaml
from structlog.testing import capture_logs

from telltale_core.config import load_config
from telltale_server.ingest import IngestService


def _send(service, h, spans, service_name="agent"):
    doc = h.otlp_doc(spans, service_name)
    return service.ingest_otlp_sync(json.dumps(doc).encode(), "application/json")


def _match(storage, proxy_id):
    return {r["proxy_span_id"]: r for r in storage.proxy_matches()}[proxy_id]


def test_M03_T04_G1_same_trace_id_linked(service, storage, h):
    """M03-T04-G1: proxy and SDK spans with the same trace ID are linked."""
    sdk = h.otlp_span("1000000000000001", h.llm_attrs("s-g1"), trace_id="b" * 32)
    proxy = h.otlp_span(
        "2000000000000001",
        h.llm_attrs("s-g1", layer="L0"),
        trace_id="b" * 32,
        start_s=0.01,
    )
    _send(service, h, [sdk])
    _send(service, h, [proxy], "litellm-proxy")
    m = _match(storage, "2000000000000001")
    assert m["sdk_span_id"] == "1000000000000001" and m["method"] == "trace"
    assert m["repo_id"] == "agent"  # repo comes from the session, not the proxy's service


def test_M03_T04_G2_same_session_model_within_window_linked(service, storage, h):
    """M03-T04-G2: no shared trace ID but same session and model within window -> linked."""
    sdk = h.otlp_span("1000000000000002", h.llm_attrs("s-g2"), trace_id="c" * 32)
    proxy = h.otlp_span(
        "2000000000000002",
        h.llm_attrs("s-g2", layer="L0", **{"gen_ai.request.model": "openai/gpt-4o-mini"}),
        trace_id="d" * 32,
        start_s=1.5,
    )
    _send(service, h, [sdk, proxy])
    m = _match(storage, "2000000000000002")
    assert m["sdk_span_id"] == "1000000000000002" and m["method"] == "window"
    assert m["ambiguous"] is False


def test_M03_T04_G3_coverage_for_unfitted_fixture(service, storage, h):
    """M03-T04-G3: coverage = 0.75 for the fixture with 3 of 4 proxy calls matched."""
    expected = yaml.safe_load((h.FIXTURES / "unfitted.expected.yaml").read_text())
    _send_raw = json.dumps(h.load_fixture("unfitted.json")).encode()
    service.ingest_otlp_sync(_send_raw, "application/json")
    matches = storage.proxy_matches()
    assert len(matches) == expected["counts"]["proxy_spans"]
    assert sum(1 for m in matches if m["sdk_span_id"]) == expected["counts"]["proxy_matched"]
    cov = storage.coverage()
    assert cov["custom-agent"]["coverage"] == expected["coverage"] == 0.75
    windows = storage.coverage_windows("custom-agent")
    assert len(windows) == 1 and windows[0]["coverage"] == 0.75
    assert windows[0]["window_s"] == load_config().ingest.coverage_window_s
    bypass = storage.list_unfitted_events(kind="bypass")
    assert len(bypass) == expected["counts"]["unmatched_proxy_spans"] == 1
    assert bypass[0]["occurrences"] == 1 and bypass[0]["model"] == "gpt-4o-mini"
    assert bypass[0]["first_span_id"] == "37283a32aca5f366"


def test_M03_T04_B1_two_candidates_nearest_chosen_and_logged(service, storage, h):
    """M03-T04-B1: two candidate SDK spans in the window -> nearest chosen, ambiguity logged."""
    far = h.otlp_span("1000000000000003", h.llm_attrs("s-b1"), trace_id="e" * 32, start_s=0.0)
    near = h.otlp_span("1000000000000004", h.llm_attrs("s-b1"), trace_id="e" * 32, start_s=1.0)
    proxy = h.otlp_span(
        "2000000000000003", h.llm_attrs("s-b1", layer="L0"), trace_id="f" * 32, start_s=1.2
    )
    with capture_logs() as logs:
        _send(service, h, [far, near, proxy])
    m = _match(storage, "2000000000000003")
    assert m["sdk_span_id"] == "1000000000000004" and m["ambiguous"] is True
    amb = [e for e in logs if e["event"] == "match.ambiguous"]
    assert amb and amb[0]["chosen"] == "1000000000000004" and amb[0]["candidates"] == 2


def test_M03_T04_B2_proxy_before_sdk_matched_later(service, storage, h):
    """M03-T04-B2: proxy span arrives before the SDK span -> matched when the SDK span arrives."""
    seen = []
    service.subscribe(seen.append)
    proxy = h.otlp_span("2000000000000005", h.llm_attrs("s-b2", layer="L0"), trace_id="1" * 32)
    _send(service, h, [proxy], "litellm-proxy")
    assert _match(storage, "2000000000000005")["sdk_span_id"] is None
    assert storage.list_unfitted_events(kind="bypass")[0]["occurrences"] == 1
    assert [e.kind for e in seen] == ["bypass"]
    assert storage.get_session("s-b2").calls == 1

    sdk = h.otlp_span("1000000000000005", h.llm_attrs("s-b2"), trace_id="1" * 32, start_s=-0.01)
    _send(service, h, [sdk])
    assert _match(storage, "2000000000000005")["sdk_span_id"] == "1000000000000005"
    assert storage.list_unfitted_events(kind="bypass") == []  # resolved
    assert storage.coverage()["agent"]["coverage"] == 1.0
    assert storage.get_session("s-b2").calls == 1  # the same call, counted once


def test_M03_T04_extra_outside_window_or_other_model_unmatched(storage, h):
    """Extra: beyond match_window_s or a different model -> unmatched; window is config."""
    sdk = h.otlp_span("1000000000000006", h.llm_attrs("s-x"), trace_id="2" * 32)
    late = h.otlp_span(
        "2000000000000006", h.llm_attrs("s-x", layer="L0"), trace_id="3" * 32, start_s=3.0
    )
    other = h.otlp_span(
        "2000000000000007",
        h.llm_attrs("s-x", layer="L0", **{"gen_ai.request.model": "gpt-4o"}),
        trace_id="4" * 32,
        start_s=0.1,
    )
    svc = IngestService(storage, None, load_config())
    _send(svc, h, [sdk, late, other])
    assert all(m["sdk_span_id"] is None for m in storage.proxy_matches())

    wide = load_config(overrides={"ingest": {"match_window_s": 5.0}})
    svc2 = IngestService(storage, None, wide)
    sdk2 = h.otlp_span("1000000000000008", h.llm_attrs("s-x"), trace_id="5" * 32, start_s=10)
    _send(svc2, h, [sdk2])  # re-matching the session with a 5 s window
    assert _match(storage, "2000000000000006")["sdk_span_id"] == "1000000000000006"
