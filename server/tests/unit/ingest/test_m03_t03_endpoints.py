"""M03-T03 — Endpoint resolution and unfitted pipes."""

from __future__ import annotations

import json

from telltale_core.models import EndpointRecord


def _endpoint(eid: str, kind: str = "tool", status: str = "provisional") -> EndpointRecord:
    return EndpointRecord(
        endpoint_id=eid,
        repo_id="coder",
        name=f"coder › {eid}",
        position="outlet",
        kind=kind,
        status=status,
    )


def test_M03_T03_G1_unfitted_fixture_gives_one_frame_event(service, storage, h):
    """M03-T03-G1: unfitted.json -> one unfitted event with the recorded frame."""
    seen = []
    service.subscribe(seen.append)
    service.ingest_otlp_sync(
        json.dumps(h.load_fixture("unfitted.json")).encode(), "application/json"
    )
    frames = storage.list_unfitted_events(kind="frame")
    assert len(frames) == 1
    ev = frames[0]
    assert (ev["frame_file"], ev["frame_function"], ev["frame_line"]) == ("utils/llm.py", "ask", 41)
    assert ev["occurrences"] == 1 and ev["session_id"] == "t-unfit"
    assert ev["model"] == "gpt-4o-mini" and ev["repo_id"] == "custom-agent"
    frame_events = [e for e in seen if e.kind == "frame"]
    assert len(frame_events) == 1
    assert frame_events[0].frame == {"file": "utils/llm.py", "function": "ask", "line": 41}
    span = storage.get_span(ev["first_span_id"])
    assert span.endpoint_id is None and span.attributes["telltale.endpoint.id"] == "unfitted"


def test_M03_T03_G2_known_endpoint_calls_counted_and_activated(service, storage, h):
    """M03-T03-G2: known endpoint spans increment its call count; provisional -> active."""
    storage.upsert_endpoint(_endpoint("ep_860083"))
    service.ingest_otlp_sync(json.dumps(h.load_fixture("loop.json")).encode(), "application/json")
    ep = storage.get_endpoint("ep_860083")
    assert ep.calls == 4  # four run_tests spans
    assert ep.status.value == "active"
    # Re-delivery does not double count.
    service.ingest_otlp_sync(json.dumps(h.load_fixture("loop.json")).encode(), "application/json")
    assert storage.get_endpoint("ep_860083").calls == 4
    # A manifest re-sync keeps the runtime count.
    storage.upsert_endpoint(_endpoint("ep_860083", status="active"))
    assert storage.get_endpoint("ep_860083").calls == 4


def test_M03_T03_B1_same_frame_fifty_times_one_event(service, storage, h):
    """M03-T03-B1: same unfitted frame seen 50 times -> one event, occurrence count 50."""
    seen = []
    service.subscribe(seen.append)
    frame = json.dumps({"file": "utils/llm.py", "function": "ask", "line": 41})
    attrs = h.llm_attrs(
        "s-50", **{"telltale.endpoint.id": "unfitted", "telltale.unfitted.frame": frame}
    )
    for batch in range(5):  # 5 requests x 10 spans
        spans = [
            h.otlp_span(f"{batch + 1:02d}{i:014x}", attrs, start_s=batch * 10 + i)
            for i in range(10)
        ]
        service.ingest_otlp_sync(json.dumps(h.otlp_doc(spans)).encode(), "application/json")
    events = storage.list_unfitted_events(kind="frame")
    assert len(events) == 1 and events[0]["occurrences"] == 50
    assert len([e for e in seen if e.kind == "frame"]) == 1  # M08 told once


def test_M03_T03_B2_unknown_endpoint_stored_and_flagged(service, storage, h):
    """M03-T03-B2: span referencing an endpoint ID not in storage -> stored, unknown_endpoint."""
    storage.upsert_endpoint(_endpoint("ep_known"))
    spans = [
        h.otlp_span("a1a1a1a1a1a1a1a1", h.llm_attrs("s-ue", **{"telltale.endpoint.id": "ep_nope"})),
        h.otlp_span(
            "b2b2b2b2b2b2b2b2", h.llm_attrs("s-ue", **{"telltale.endpoint.id": "ep_known"})
        ),
    ]
    service.ingest_otlp_sync(json.dumps(h.otlp_doc(spans)).encode(), "application/json")
    unknown = storage.get_span_row("a1a1a1a1a1a1a1a1")
    known = storage.get_span_row("b2b2b2b2b2b2b2b2")
    assert unknown["endpoint_id"] == "ep_nope" and unknown["unknown_endpoint"] is True
    assert known["unknown_endpoint"] is False
    assert storage.get_endpoint("ep_nope") is None  # not invented by ingest


def test_M03_T03_extra_manifest_kind_drives_event_type(service, storage, h):
    """Extra (M03-Q2): the stored endpoint's kind wins over tool-name rules."""
    storage.upsert_endpoint(_endpoint("ep_sh", kind="shell"))
    attrs = {
        "gen_ai.operation.name": "execute_tool",
        "gen_ai.tool.name": "do_stuff",
        "gen_ai.conversation.id": "s-kind",
        "telltale.endpoint.id": "ep_sh",
    }
    spans = [
        h.otlp_span("c3c3c3c3c3c3c3c3", attrs),
        h.otlp_span("d4d4d4d4d4d4d4d4", {**attrs, "telltale.endpoint.id": "ep_other"}),
    ]
    service.ingest_otlp_sync(json.dumps(h.otlp_doc(spans)).encode(), "application/json")
    assert storage.get_span("c3c3c3c3c3c3c3c3").event_type.value == "shell"
    assert storage.get_span("d4d4d4d4d4d4d4d4").event_type.value == "tool_call"


def test_M03_T03_extra_agent_root_unfitted_spans_are_not_pipes(service, storage, h):
    """Extra: agent/workflow root spans tagged unfitted (no model call) make no event."""
    for name in ("admission.json", "clean_session.json", "secret_leak.json"):
        service.ingest_otlp_sync(json.dumps(h.load_fixture(name)).encode(), "application/json")
    assert storage.list_unfitted_events(status=None) == []


def test_M03_T03_extra_listener_errors_never_break_ingest(service, storage, h):
    """Extra: a failing M08 listener is logged and ingest still succeeds."""

    def boom(_ev):
        raise RuntimeError("listener down")

    service.subscribe(boom)
    res = service.ingest_otlp_sync(
        json.dumps(h.load_fixture("unfitted.json")).encode(), "application/json"
    )
    assert res.accepted == 7
