"""M01-T03: @telltale.capture decorator (L3) and telltale.span()."""

from __future__ import annotations

import asyncio
import inspect
import json
import socket
import time
import traceback

import pytest

import telltale
from telltale.testing import GcPauses, finished_spans, percentile, span_attrs

pytestmark = pytest.mark.unit

PARSER_MANIFEST = """\
version: 1
repo: test-agent
endpoints:
  - id: ep_2c81d0
    name: "test-agent › ask_model"
    position: outlet
    kind: llm
    location: { file: agent.py, symbol: ask_model }
parsers:
  custom_client:
    model: result.meta.model_name
    input_tokens: result.meta.usage.in
    output_tokens: result.meta.usage.out
    input: args.prompt
    output: result.text
  broken:
    input_tokens: result.does.not.exist
"""


@pytest.fixture
def init_mem(exporter, tmp_path):
    def start(manifest: str | None = None) -> None:
        path = None
        if manifest is not None:
            path = tmp_path / "telltale.yaml"
            path.write_text(manifest)
        assert telltale.init(service="t03", manifest=path, exporter=exporter)

    return start


def test_M01_T03_G1_sync_tool_span_with_args_and_result(exporter, init_mem) -> None:
    init_mem()

    @telltale.capture(endpoint="ep_7f3a91", kind="tool")
    def search_orders(customer_id: str, limit: int = 5) -> list[str]:
        return [f"{customer_id}-order-{i}" for i in range(2)]

    assert search_orders("c-1", limit=2) == ["c-1-order-0", "c-1-order-1"]
    (span,) = finished_spans(exporter)
    a = span_attrs(span)
    assert a["telltale.event.type"] == "tool_call"
    assert a["telltale.endpoint.id"] == "ep_7f3a91"
    assert a["telltale.capture.layer"] == "L3"
    assert (
        a["gen_ai.tool.name"]
        == "test_M01_T03_G1_sync_tool_span_with_args_and_result.<locals>.search_orders"
    )
    assert json.loads(a["telltale.input"]) == {"customer_id": "c-1", "limit": 2}
    assert json.loads(a["telltale.output"]) == ["c-1-order-0", "c-1-order-1"]
    assert span.status.status_code.name == "UNSET"


def test_M01_T03_G2_async_span_covers_awaited_work(exporter, init_mem) -> None:
    init_mem()

    @telltale.capture(endpoint="ep_aaaaaa", kind="tool")
    async def slow(x: int) -> int:
        await asyncio.sleep(0.05)
        return x + 1

    assert asyncio.run(slow(1)) == 2
    (span,) = finished_spans(exporter)
    assert (span.end_time - span.start_time) / 1e9 >= 0.05
    assert json.loads(span_attrs(span)["telltale.output"]) == 2


def test_M01_T03_G3_generator_span_closes_when_exhausted(exporter, init_mem) -> None:
    init_mem()

    @telltale.capture(endpoint="ep_bbbbbb", kind="tool")
    def numbers(n: int):
        yield from range(n)

    gen = numbers(3)
    assert next(gen) == 0
    assert finished_spans(exporter) == []  # still open
    assert list(gen) == [1, 2]
    (span,) = finished_spans(exporter)
    assert json.loads(span_attrs(span)["telltale.output"]) == [0, 1, 2]


def test_M01_T03_G4_parse_custom_client_extracts_tokens(exporter, init_mem) -> None:
    init_mem(PARSER_MANIFEST)

    @telltale.capture(endpoint="ep_2c81d0", kind="llm", parse="custom_client")
    def ask_model(prompt: str) -> dict:
        return {"text": "42", "meta": {"model_name": "inhouse-7b", "usage": {"in": 17, "out": 3}}}

    assert ask_model("what is 6*7?")["text"] == "42"
    (span,) = finished_spans(exporter)
    a = span_attrs(span)
    assert a["telltale.event.type"] == "llm_call"
    assert a["gen_ai.request.model"] == "inhouse-7b"
    assert a["gen_ai.usage.input_tokens"] == 17
    assert a["gen_ai.usage.output_tokens"] == 3
    assert a["telltale.input"] == "what is 6*7?"
    assert a["telltale.output"] == "42"


def test_M01_T03_G4_extra_registered_parser_function(exporter, init_mem) -> None:
    init_mem()

    class Resp:
        def __init__(self) -> None:
            self.tokens = (9, 4)

    telltale.register_parser(
        "obj_client",
        lambda result, args: {"input_tokens": result.tokens[0], "output_tokens": result.tokens[1]},
    )

    @telltale.capture(kind="llm", parse="obj_client")
    def call() -> Resp:
        return Resp()

    call()
    (span,) = finished_spans(exporter)
    assert span_attrs(span)["gen_ai.usage.input_tokens"] == 9
    assert span_attrs(span)["gen_ai.usage.output_tokens"] == 4


def test_M01_T03_B1_exception_propagates_unchanged(exporter, init_mem) -> None:
    init_mem()
    original: list[BaseException] = []

    def raw(x: int) -> int:
        err = ValueError(f"bad value {x}")
        original.append(err)
        raise err

    wrapped = telltale.capture(endpoint="ep_cccccc", kind="tool")(raw)
    with pytest.raises(ValueError) as info:
        wrapped(3)
    assert info.value is original[0]
    frames = traceback.extract_tb(info.value.__traceback__)
    assert frames[-1].name == "raw" and frames[-1].line == "raise err"
    (span,) = finished_spans(exporter)
    assert span.status.status_code.name == "ERROR"
    assert "ValueError" in span.status.description
    assert any(e.name == "exception" for e in span.events)


def test_M01_T03_B2_parse_bug_keeps_span_and_result(exporter, init_mem) -> None:
    init_mem(PARSER_MANIFEST)
    result = {"text": "fine"}

    @telltale.capture(endpoint="ep_2c81d0", kind="llm", parse="broken")
    def ask_model(prompt: str) -> dict:
        return result

    def explode(result, args):
        raise ZeroDivisionError("parser bug")

    telltale.register_parser("explodes", explode)

    @telltale.capture(kind="llm", parse="explodes")
    def other() -> str:
        return "unchanged"

    assert ask_model("q") is result
    assert other() == "unchanged"
    spans = finished_spans(exporter)
    assert len(spans) == 2
    for span in spans:
        a = span_attrs(span)
        assert "gen_ai.usage.input_tokens" not in a
        assert span.status.status_code.name == "UNSET"


def test_M01_T03_B3_non_serialisable_argument_recorded_as_repr(exporter, init_mem) -> None:
    init_mem()

    @telltale.capture(kind="tool")
    def use(sock: socket.socket, n: int) -> str:
        return "used"

    with socket.socket() as sock:
        assert use(sock, 1) == "used"
    (span,) = finished_spans(exporter)
    recorded = json.loads(span_attrs(span)["telltale.input"])
    assert recorded["n"] == 1
    assert recorded["sock"].startswith("<socket.socket")


def test_M01_T03_B4_disabled_sdk_zero_overhead_path(monkeypatch, exporter) -> None:
    monkeypatch.setenv("TELLTALE_ENABLED", "false")

    def plain(x: int) -> int:
        return x

    decorated = telltale.capture(kind="tool")(plain)
    assert decorated is plain  # no wrapper at all
    assert telltale.init(service="off", manifest=None, exporter=exporter) is False
    assert decorated(5) == 5
    with telltale.span("manual", kind="llm") as s:
        s.set("k", "v")
        assert s.recording is False
    assert exporter.get_finished_spans() == ()


def test_M01_T03_B4_extra_not_initialised_no_span(exporter) -> None:
    @telltale.capture(kind="tool")
    def f() -> int:
        return 1

    # D-09: p99 over individually timed calls not overlapping a GC pause
    samples = []
    with GcPauses() as gcp:
        for _ in range(10_000):
            t0 = time.perf_counter()
            f()
            t1 = time.perf_counter()
            samples.append((t1 - t0, t0, t1))
    clean = [d for d, a, b in samples if not gcp.overlaps(a, b)]
    p99 = percentile(clean, 0.99)
    worst = max(d for d, _, _ in samples)
    print(f"inactive decorator: p99 {p99 * 1e6:.2f} µs, worst {worst * 1e6:.1f} µs")
    assert p99 < 5e-6, f"p99 {p99 * 1e6:.2f} µs per call when inactive"
    assert exporter.get_finished_spans() == ()


def test_M01_T03_extra_preserves_signature_doc_wrapped() -> None:
    def search(customer_id: str, *, limit: int = 3) -> list[str]:
        """Find orders."""
        return []

    wrapped = telltale.capture(endpoint="ep_dddddd", kind="tool")(search)
    assert wrapped.__wrapped__ is search
    assert wrapped.__doc__ == "Find orders."
    assert wrapped.__name__ == "search"
    assert inspect.signature(wrapped) == inspect.signature(search)

    async def agen():
        yield 1

    assert inspect.isasyncgenfunction(telltale.capture(agen))


def test_M01_T03_extra_manual_span_and_async_generator(exporter, init_mem) -> None:
    init_mem()
    with telltale.span("plan", endpoint="ep_eeeeee", kind="llm") as s:
        s.record_input("prompt text")
        s.usage(model="m", input_tokens=10, output_tokens=2)
        s.record_output("reply")

    @telltale.capture(kind="tool")
    async def ticks(n: int):
        for i in range(n):
            await asyncio.sleep(0)
            yield i

    async def consume() -> list[int]:
        return [i async for i in ticks(3)]

    assert asyncio.run(consume()) == [0, 1, 2]
    spans = finished_spans(exporter)
    plan = next(s for s in spans if s.name == "plan")
    a = span_attrs(plan)
    assert a["telltale.event.type"] == "llm_call"
    assert a["gen_ai.usage.input_tokens"] == 10
    assert a["telltale.input"] == "prompt text"
    tick = next(s for s in spans if s.name.endswith("ticks"))
    assert json.loads(span_attrs(tick)["telltale.output"]) == [0, 1, 2]


def test_M01_T03_extra_nested_spans_parent_child(exporter, init_mem) -> None:
    init_mem()

    @telltale.capture(kind="tool")
    def inner() -> int:
        return 1

    @telltale.capture(kind="handoff")
    def outer() -> int:
        return inner() + 1

    assert outer() == 2
    spans = {s.name.rsplit(".", 1)[-1]: s for s in finished_spans(exporter)}
    assert spans["inner"].parent.span_id == spans["outer"].context.span_id
    assert span_attrs(spans["outer"])["telltale.event.type"] == "handoff"
