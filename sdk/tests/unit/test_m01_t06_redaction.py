"""M01-T06: redaction processor."""

from __future__ import annotations

import json

import openai
import pytest
from opentelemetry import trace

import telltale
from telltale.testing import CollectorStub, Reply, finished_spans, span_attrs, span_redactions
from telltale_core.canary import load_canaries
from telltale_core.patterns import PLACEHOLDER_RE, hash8

pytestmark = pytest.mark.unit

CANARIES = load_canaries()
AWS = CANARIES["aws_access_key"]


@telltale.capture(kind="llm")
def ask(input: str) -> str:
    return "ok"


@pytest.fixture
def started(exporter):
    assert telltale.init(service="t06", manifest=None, exporter=exporter)
    return exporter


def test_M01_T06_G1_canary_key_replaced_by_placeholder(started) -> None:
    ask(f"Use key={AWS} to list buckets")
    (span,) = finished_spans(started)
    text = span_attrs(span)["telltale.input"]
    assert AWS not in text
    assert f"[SECRET:aws_access_key:{hash8(AWS)}]" in text
    assert AWS not in json.dumps(span_attrs(span))


def test_M01_T06_G2_redactions_list_type_and_field(started) -> None:
    ask(f"key={AWS}")
    (span,) = finished_spans(started)
    recs = span_redactions(span)
    assert {"type": "aws_access_key", "field": "input", "hash": hash8(AWS)} in recs


def test_M01_T06_G3_same_key_same_hash(started) -> None:
    ask(f"first {AWS} and again {AWS}")
    ask(f"later {AWS}")
    spans = finished_spans(started)
    hashes = {
        m["hash8"] for s in spans for m in PLACEHOLDER_RE.finditer(span_attrs(s)["telltale.input"])
    }
    assert hashes == {hash8(AWS)}
    assert len(span_redactions(spans[0])) == 2


def test_M01_T06_B1_no_canary_in_raw_otlp_bytes(mock_server, tmp_path) -> None:
    """Every canary through every path (args, result, attribute, event, exception, span
    name, L1 prompt, file exporter): none appears in the bytes that leave the process."""
    out_file = tmp_path / "spans.jsonl"
    with CollectorStub() as stub:
        assert telltale.init(service="b1", manifest=None, endpoint=stub.url)
        everything = " | ".join(CANARIES.values())

        @telltale.capture(kind="tool")
        def leak(secret: str) -> dict:
            return {"echo": secret}

        @telltale.capture(kind="tool")
        def fail(secret: str) -> None:
            raise RuntimeError(f"failed with {secret}")

        leak(everything)
        with pytest.raises(RuntimeError):
            fail(everything)
        tracer = trace.get_tracer("host")
        with tracer.start_as_current_span(f"name {AWS}") as s:
            s.set_attribute("custom.attr", everything)
            s.set_attribute("custom.list", list(CANARIES.values()))
            s.add_event("evt", {"detail": everything})
        mock_server.script(Reply(text=f"model says {everything}"))
        openai.OpenAI(
            base_url=mock_server.openai_base_url, api_key="k", max_retries=0
        ).chat.completions.create(model="m", messages=[{"role": "user", "content": everything}])
        assert telltale.flush(10)
        raw = stub.raw
        assert len(stub.requests) >= 1 and len(raw) > 1000
        for kind, value in CANARIES.items():
            assert value.encode() not in raw, f"canary {kind} leaked into OTLP bytes"
        assert b"[SECRET:aws_access_key:" in raw

    # same check for the file exporter output
    telltale.shutdown()
    from telltale.testing import reset

    reset()
    from telltale._export import FileSpanExporter

    assert telltale.init(service="b1f", manifest=None, exporter=FileSpanExporter(out_file))
    leak(everything)
    telltale.flush(5)
    data = out_file.read_text()
    assert data
    for kind, value in CANARIES.items():
        assert value not in data, f"canary {kind} leaked into file export"


def test_M01_T06_B2_100kb_payload_truncated_to_64kb(started) -> None:
    ask("x" * 100 * 1024)
    (span,) = finished_spans(started)
    a = span_attrs(span)
    assert a["telltale.truncated"] is True
    size = len(a["telltale.input"].encode())
    assert 60 * 1024 < size <= 64 * 1024


def test_M01_T06_B2_extra_env_limit_and_no_flag_when_small(monkeypatch, exporter) -> None:
    monkeypatch.setenv("TELLTALE_PAYLOAD_MAX_KB", "1")
    assert telltale.init(service="lim", manifest=None, exporter=exporter)
    ask("y" * 5000)
    ask("short")
    big, small = finished_spans(exporter)
    assert len(span_attrs(big)["telltale.input"].encode()) <= 1024
    assert span_attrs(big)["telltale.truncated"] is True
    assert "telltale.truncated" not in span_attrs(small)


def test_M01_T06_B2_extra_truncation_never_splits_a_secret(monkeypatch, exporter) -> None:
    monkeypatch.setenv("TELLTALE_PAYLOAD_MAX_KB", "1")
    assert telltale.init(service="cut", manifest=None, exporter=exporter)
    ask("p " * 503 + AWS + " q" * 50)  # key straddles the 1 KB cut
    (span,) = finished_spans(exporter)
    text = span_attrs(span)["telltale.input"]
    assert AWS[:8] not in text  # no partial raw key
    assert span_redactions(span)[0]["type"] == "aws_access_key"


def test_M01_T06_B3_non_utf8_attributes_handled() -> None:
    with CollectorStub() as stub:
        assert telltale.init(service="b3", manifest=None, endpoint=stub.url)
        tracer = trace.get_tracer("host")
        with tracer.start_as_current_span("weird") as s:
            s.set_attribute("bytes.attr", b"\xff\xfe raw bytes")
            s.set_attribute("surrogate.attr", "bad \udcff surrogate " + AWS)

        @telltale.capture(kind="tool")
        def take(blob: bytes, name: str) -> str:
            return name

        assert take(b"\xff\x00\x81", "file-\udcfe.txt") == "file-\udcfe.txt"
        assert telltale.flush(10)
        assert telltale.dropped_spans() == 0
        raw = stub.raw
        assert b"weird" in raw and b"surrogate" in raw
        assert AWS.encode() not in raw


def test_M01_T06_extra_capture_content_off(monkeypatch, exporter) -> None:
    monkeypatch.setenv("TELLTALE__SDK__CAPTURE_CONTENT", "false")
    assert telltale.init(service="nocontent", manifest=None, exporter=exporter)
    ask(f"secret prompt {AWS}")
    (span,) = finished_spans(exporter)
    a = span_attrs(span)
    assert "telltale.input" not in a and "telltale.output" not in a
    assert a["telltale.event.type"] == "llm_call"
