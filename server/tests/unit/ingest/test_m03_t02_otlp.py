"""M03-T02 — OTLP ingest and normalisation."""

from __future__ import annotations

import gzip
import json
from pathlib import Path

import pytest
import yaml
from structlog.testing import capture_logs

from telltale_core.canary import load_canaries
from telltale_server.storage import PriceTable

OTLP_FIXTURES = sorted(
    p.name for p in (Path(__file__).resolve().parents[4] / "fixtures" / "otlp").glob("*.json")
)


def _expected(h, name: str) -> dict:
    return yaml.safe_load((h.FIXTURES / name.replace(".json", ".expected.yaml")).read_text())


def _ingest_fixture(client, h, name: str):
    data = h.load_fixture(name)
    if name == "claude_code_hooks.json":
        return client.post("/ingest/hook", json=data)
    return client.post("/ingest/otlp", json=data)


@pytest.mark.parametrize("name", OTLP_FIXTURES)
def test_M03_T02_G1_each_fixture_ingests_with_expected_counts(client, storage, h, name):
    """M03-T02-G1: each fixtures/otlp/*.json ingests and produces the expected row counts."""
    resp = _ingest_fixture(client, h, name)
    assert resp.status_code in (200, 202), resp.text
    counts = _expected(h, name)["counts"]
    got = storage.counts()
    assert got["sessions"] == counts["sessions"]
    assert got["spans"] == counts["spans"]
    assert resp.json()["accepted"] == counts["spans"]


def _oi_and_ol(h):
    common = {
        "gen_ai.conversation.id": "t-norm",
        "telltale.session.source": "langgraph.thread_id",
        "telltale.endpoint.id": "ep_b6b74d",
        "telltale.capture.layer": "L2",
        "telltale.agent": "support-agent",
        "telltale.loop.step": 1,
    }
    oi = {
        "openinference.span.kind": "LLM",
        "llm.provider": "anthropic",
        "llm.model_name": "claude-sonnet",
        "llm.token_count.prompt": 812,
        "llm.token_count.completion": 96,
        "llm.token_count.prompt_details.cache_read": 5,
        "input.value": "Where is order 991?",
        "output.value": "It shipped yesterday.",
        **common,
    }
    ol = {
        "gen_ai.system": "Anthropic",
        "gen_ai.request.model": "claude-sonnet",
        "gen_ai.usage.prompt_tokens": 812,
        "gen_ai.usage.completion_tokens": 96,
        "gen_ai.usage.cache_read_input_tokens": 5,
        "gen_ai.prompt.0.role": "user",
        "gen_ai.prompt.0.content": "Where is order 991?",
        "gen_ai.completion.0.content": "It shipped yesterday.",
        "llm.request.type": "chat",
        **common,
    }
    return (
        h.otlp_doc([h.otlp_span("1111111111111111", oi, name="chat")], "support-agent"),
        h.otlp_doc([h.otlp_span("1111111111111111", ol, name="chat")], "support-agent"),
    )


def test_M03_T02_G2_openinference_and_openllmetry_normalise_identically(tmp_path, h, settings):
    """M03-T02-G2: OpenInference and OpenLLMetry versions of one call give identical rows.

    Only the ``extra`` column differs (it keeps each instrumentor's own unknown keys)."""
    from telltale_server.ingest import IngestService
    from telltale_server.storage import DuckDBStorage

    rows = []
    for i, doc in enumerate(_oi_and_ol(h)):
        with DuckDBStorage(tmp_path / f"n{i}.duckdb") as st:
            IngestService(st, None, settings).ingest_otlp_sync(
                json.dumps(doc).encode(), "application/json"
            )
            row = st.get_span_row("1111111111111111")
            payload = st.get_payload(row["payload_hash"])
            session = st.get_session("t-norm")
            row.pop("extra")
            row.pop("ingested_at")
            rows.append((row, payload, session))
    (a, pa, sa), (b, pb, sb) = rows
    assert a == b
    # expires_at is "now + retention", so it differs by the time between the two ingests.
    assert pa.model_dump(exclude={"expires_at"}) == pb.model_dump(exclude={"expires_at"})
    assert sa == sb
    assert a["event_type"] == "llm_call" and a["provider"] == "anthropic"
    assert a["input_tokens"] == 812 and a["cache_read"] == 5
    assert pa.input_redacted == "Where is order 991?"


def test_M03_T02_G3_session_totals_equal_sum_of_span_tokens(client, storage, h):
    """M03-T02-G3: session totals equal the sum of span tokens (matched proxy spans excluded)."""
    for name in OTLP_FIXTURES:
        assert _ingest_fixture(client, h, name).status_code in (200, 202)
    matched = {r["proxy_span_id"] for r in storage.proxy_matches() if r["sdk_span_id"]}
    for session in storage.list_sessions():
        spans = [
            s
            for s in storage.session_spans(session.session_id)
            if s.event_type.value != "handoff" and s.span_id not in matched
        ]
        assert session.calls == len(spans)
        assert session.input_tokens == sum(s.input_tokens or 0 for s in spans)
        assert session.output_tokens == sum(s.output_tokens or 0 for s in spans)
    t_unfit = storage.get_session("t-unfit")
    assert t_unfit.input_tokens == 4 * 300  # 3 SDK calls + 1 call that bypassed the SDK
    assert storage.get_session("t-demo").cost_usd > 0


@pytest.mark.parametrize(
    "body,ctype,reason",
    [
        (b"{not json", "application/json", "not valid JSON"),
        (b'{"resourceSpans": {}}', "application/json", "expected a list"),
        (b"\x0a\xff\xff", "application/x-protobuf", "protobuf"),
    ],
)
def test_M03_T02_B1_malformed_otlp_is_rejected(client, storage, body, ctype, reason):
    """M03-T02-B1: malformed OTLP -> 400 with a reason; nothing written."""
    resp = client.post("/ingest/otlp", content=body, headers={"content-type": ctype})
    assert resp.status_code == 400
    assert reason in resp.json()["detail"]
    assert storage.counts()["spans"] == 0 and storage.counts()["sessions"] == 0


def test_M03_T02_B1_one_bad_span_rejects_the_whole_request(client, storage, h):
    """M03-T02-B1: one invalid span (bad traceId) in a batch -> 400, no span stored."""
    good = h.otlp_span("2222222222222222", h.llm_attrs("s-b1"))
    bad = h.otlp_span("3333333333333333", h.llm_attrs("s-b1"), trace_id="xyz")
    missing = h.otlp_span("4444444444444444", h.llm_attrs("s-b1"))
    missing.pop("startTimeUnixNano")
    for spans, why in (([good, bad], "bad traceId"), ([good, missing], "startTimeUnixNano")):
        resp = client.post("/ingest/otlp", json=h.otlp_doc(spans))
        assert resp.status_code == 400 and why in resp.json()["detail"]
    assert storage.counts()["spans"] == 0


def test_M03_T02_B2_unknown_attributes_kept_in_extra(client, storage, h):
    """M03-T02-B2: span with unknown attributes -> stored; unknowns in the extra column."""
    attrs = h.llm_attrs("s-b2", **{"my.custom.flag": "yes", "gen_ai.prompt.0.role": "user"})
    resp = client.post("/ingest/otlp", json=h.otlp_doc([h.otlp_span("5555555555555555", attrs)]))
    assert resp.status_code == 200
    row = storage.get_span_row("5555555555555555")
    assert row["extra"] == {"my.custom.flag": "yes", "gen_ai.prompt.0.role": "user"}
    assert "my.custom.flag" not in row["attributes"]


def test_M03_T02_B3_duplicate_span_stored_once(client, storage, service, h):
    """M03-T02-B3: duplicate span ID delivered twice -> stored once (idempotent)."""
    span = h.otlp_span("6666666666666666", h.llm_attrs("s-b3", **{"telltale.input": "hi"}))
    doc = h.otlp_doc([span])
    first = client.post("/ingest/otlp", json=doc).json()
    before = storage.counts()
    calls = storage.get_session("s-b3").calls
    second = client.post("/ingest/otlp", json=doc).json()
    assert first["accepted"] == 1 and second == {**second, "accepted": 0, "duplicates": 1}
    assert storage.counts() == before
    assert storage.get_session("s-b3").calls == calls == 1
    both = client.post("/ingest/otlp", json=h.otlp_doc([span, span])).json()
    assert both["accepted"] == 0 and both["duplicates"] == 2
    assert service.queue.size() == 1  # enqueued exactly once


def test_M03_T02_B4_unknown_model_cost_null_warn_once(storage, settings, h):
    """M03-T02-B4: unknown model in the price table -> cost null, warning once per model."""
    from telltale_server.ingest import IngestService

    svc = IngestService(storage, None, settings, prices=PriceTable.load())
    spans = [
        h.otlp_span(f"77777777777777{i:02d}", h.llm_attrs("s-b4", model="mystery-model-x"))
        for i in range(3)
    ]
    with capture_logs() as logs:
        svc.ingest_otlp_sync(json.dumps(h.otlp_doc(spans)).encode(), "application/json")
    warnings = [e for e in logs if e["event"] == "prices.unknown_model"]
    assert len(warnings) == 1 and warnings[0]["model"] == "mystery-model-x"
    assert all(storage.get_span_row(s["spanId"])["cost_usd"] is None for s in spans)
    assert storage.get_session("s-b4").cost_usd is None
    assert svc.prices.warned == {"mystery-model-x"}


def test_M03_T02_extra_known_model_cost_and_snapshot_source(storage, settings, h):
    """Extra: a model in the vendored snapshot gets a cost; the snapshot records its source."""
    prices = PriceTable.load()
    assert prices.source["commit"] and "litellm" in prices.source["source"]
    assert prices.cost("gpt-4o-mini", input_tokens=1_000_000, output_tokens=0) == pytest.approx(
        0.15
    )
    assert prices.lookup("openai/gpt-4o-mini") == prices.lookup("gpt-4o-mini")
    assert prices.lookup("claude-sonnet") is not None  # alias in prices.yaml


def test_M03_T02_extra_protobuf_and_gzip_match_json(tmp_path, h, settings):
    """Extra: protobuf and gzip-compressed bodies store the same rows as plain JSON."""
    from telltale_server.ingest import IngestService
    from telltale_server.storage import DuckDBStorage

    doc = h.load_fixture("clean_session.json")
    bodies = [
        (json.dumps(doc).encode(), "application/json", None),
        (h.to_protobuf(doc), "application/x-protobuf", None),
        (gzip.compress(json.dumps(doc).encode()), "application/json", "gzip"),
    ]
    results = []
    for i, (body, ctype, enc) in enumerate(bodies):
        with DuckDBStorage(tmp_path / f"p{i}.duckdb") as st:
            IngestService(st, None, settings).ingest_otlp_sync(body, ctype, enc)
            rows = st.query("SELECT * EXCLUDE (ingested_at) FROM spans ORDER BY span_id")
            results.append(rows)
    assert results[0] == results[1] == results[2] and len(results[0]) == 4


def test_M03_T02_extra_protobuf_route_and_415(client, h):
    """Extra: protobuf requests get a protobuf response; unknown content type -> 415."""
    body = h.to_protobuf(h.load_fixture("secret_leak.json"))
    resp = client.post(
        "/ingest/otlp", content=body, headers={"content-type": "application/x-protobuf"}
    )
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "application/x-protobuf"
    assert (
        client.post(
            "/ingest/otlp", content=b"x", headers={"content-type": "text/plain"}
        ).status_code
        == 415
    )


def test_M03_T02_extra_never_writes_raw_secrets(client, storage, h, tmp_path):
    """Extra (acceptance): raw canary secrets in content, attributes, extras and names are
    redacted before storage; the DuckDB file contains none of them."""
    canaries = load_canaries()
    text = " ".join(canaries.values())
    attrs = h.llm_attrs(
        "s-secret",
        **{
            "telltale.input": f"use {text}",
            "telltale.output": canaries["openai_key"],
            "telltale.agent": canaries["github_token"],
            "my.custom": canaries["aws_access_key"],
        },
    )
    span = h.otlp_span("8888888888888888", attrs, name=f"call {canaries['slack_token']}")
    assert client.post("/ingest/otlp", json=h.otlp_doc([span])).status_code == 200
    row = storage.get_span_row("8888888888888888")
    payload = storage.get_payload(row["payload_hash"])
    dumped = json.dumps([row, payload.model_dump()], default=str)
    for kind, value in canaries.items():
        assert value not in dumped, kind
    assert "[SECRET:aws_access_key:" in payload.input_redacted
    storage.close()
    raw = (tmp_path / "ingest.duckdb").read_bytes()
    for kind, value in canaries.items():
        if kind != "pem_private_key":  # multi-line; covered by the JSON check above
            assert value.encode() not in raw, kind
