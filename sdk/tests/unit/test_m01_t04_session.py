"""M01-T04: session resolver."""

from __future__ import annotations

import asyncio
import json
import subprocess
import sys
import textwrap
import uuid
from concurrent.futures import ThreadPoolExecutor
from typing import TypedDict

import pytest
from langgraph.graph import END, START, StateGraph

import telltale
from telltale.testing import finished_spans, span_attrs

pytestmark = pytest.mark.unit

CONV = "gen_ai.conversation.id"
SRC = "telltale.session.source"


@pytest.fixture
def started(exporter):
    assert telltale.init(service="t04", manifest=None, exporter=exporter)
    return exporter


@telltale.capture(kind="tool")
def lookup(q: str) -> str:
    return f"result for {q}"


class GState(TypedDict):
    query: str
    answer: str


def _graph():
    def search(state: GState) -> dict:
        return {"answer": lookup(state["query"])}

    def finish(state: GState) -> dict:
        with telltale.span("finish", kind="llm") as s:
            s.record_output(state["answer"])
        return {}

    g = StateGraph(GState)
    g.add_node("search", search)
    g.add_node("finish", finish)
    g.add_edge(START, "search")
    g.add_edge("search", "finish")
    g.add_edge("finish", END)
    return g.compile()


def test_M01_T04_G1_langgraph_thread_id_is_the_session(started) -> None:
    out = _graph().invoke({"query": "orders"}, {"configurable": {"thread_id": "t-1"}})
    assert out["answer"] == "result for orders"
    spans = finished_spans(started)
    assert len(spans) >= 4  # LangGraph, nodes, tool, manual span
    for span in spans:
        assert span_attrs(span)[CONV] == "t-1", span.name
        assert span_attrs(span)[SRC] == "langgraph.thread_id"


def test_M01_T04_G1_extra_langgraph_async_and_outside_run(started) -> None:
    asyncio.run(_graph().ainvoke({"query": "a"}, {"configurable": {"thread_id": "t-async"}}))
    lookup("after the run")
    spans = finished_spans(started)
    after = [s for s in spans if "after the run" in span_attrs(s).get("telltale.input", "")]
    inside = [s for s in spans if s not in after]
    assert {span_attrs(s)[CONV] for s in inside} == {"t-async"}
    assert span_attrs(after[0])[SRC] == "generated"  # framework session ends with the run


def test_M01_T04_G2_explicit_session_context(started) -> None:
    with telltale.session("s-9"):
        lookup("x")
        with telltale.span("manual"):
            pass
    lookup("outside")
    spans = finished_spans(started)
    inside = [s for s in spans if "outside" not in span_attrs(s).get("telltale.input", "")]
    assert len(inside) == 2
    for s in inside:
        assert span_attrs(s)[CONV] == "s-9"
        assert span_attrs(s)[SRC] == "telltale.session"
    outside = [s for s in spans if s not in inside]
    assert span_attrs(outside[0])[CONV] != "s-9"


CHILD = textwrap.dedent(
    """
    import telltale
    from opentelemetry import trace
    assert telltale.init(service="child", manifest=None)
    with trace.get_tracer("child").start_as_current_span("child-work"):
        pass
    telltale.shutdown()
    """
)


def test_M01_T04_G3_subprocess_child_env_same_session(started, tmp_path) -> None:
    out_file = tmp_path / "child.jsonl"
    with telltale.session("s-parent"), telltale.span("parent") as _:
        env = telltale.child_env()
        env.update(
            {
                "TELLTALE__SDK__EXPORTER": "file",
                "TELLTALE__SDK__EXPORT_PATH": str(out_file),
                "TELLTALE_COMMIT": "testsha",
            }
        )
        proc = subprocess.run(
            [sys.executable, "-c", CHILD], env=env, capture_output=True, text=True, timeout=60
        )
    assert proc.returncode == 0, proc.stderr
    assert env["TELLTALE_SESSION_ID"] == "s-parent"
    lines = [json.loads(line) for line in out_file.read_text().splitlines()]
    spans = [
        s
        for req in lines
        for rs in req["resourceSpans"]
        for ss in rs["scopeSpans"]
        for s in ss["spans"]
    ]
    child = next(s for s in spans if s["name"] == "child-work")
    attrs = {a["key"]: next(iter(a["value"].values())) for a in child["attributes"]}
    assert attrs[CONV] == "s-parent"
    assert attrs[SRC] == "env.TELLTALE_SESSION_ID"
    parent = next(s for s in finished_spans(started) if s.name == "parent")
    assert child["traceId"] == format(parent.context.trace_id, "032x")  # traceparent propagated


def test_M01_T04_G4_generated_uuid_shared_by_run(started) -> None:
    lookup("a")
    with telltale.span("b"):
        lookup("c")
    with ThreadPoolExecutor(1) as pool:
        pool.submit(lookup, "d").result()
    spans = finished_spans(started)
    ids = {span_attrs(s)[CONV] for s in spans}
    assert len(spans) == 4 and len(ids) == 1
    uuid.UUID(ids.pop())
    assert {span_attrs(s)[SRC] for s in spans} == {"generated"}


def test_M01_T04_B1_concurrent_tasks_do_not_mix(started) -> None:
    async def worker(sid: str) -> None:
        with telltale.session(sid):
            for i in range(5):
                await asyncio.sleep(0.001)
                lookup(f"{sid}:{i}")

    async def main() -> None:
        await asyncio.gather(worker("task-a"), worker("task-b"))

    asyncio.run(main())
    spans = finished_spans(started)
    assert len(spans) == 10
    for s in spans:
        owner = json.loads(span_attrs(s)["telltale.input"])["q"].split(":")[0]
        assert span_attrs(s)[CONV] == owner


def test_M01_T04_B2_thread_pool_never_inherits_stale_session(started) -> None:
    def in_session() -> None:
        with telltale.session("w-1"):
            lookup("inside-worker-session")

    with telltale.session("s-main"), ThreadPoolExecutor(max_workers=1) as pool:
        pool.submit(lookup, "worker-no-context").result()
        pool.submit(in_session).result()
        pool.submit(lookup, "worker-after").result()
    spans = {json.loads(span_attrs(s)["telltale.input"])["q"]: s for s in finished_spans(started)}
    fallback = telltale.current_session()
    assert fallback[1] == "generated"
    for q in ("worker-no-context", "worker-after"):
        assert span_attrs(spans[q])[CONV] == fallback[0], q
        assert span_attrs(spans[q])[SRC] == "generated"
    assert span_attrs(spans["inside-worker-session"])[CONV] == "w-1"


@pytest.mark.parametrize("value", ["", "   ", "bad\nid"])
def test_M01_T04_B3_malformed_env_session_ignored(monkeypatch, exporter, value) -> None:
    monkeypatch.setenv("TELLTALE_SESSION_ID", value)
    assert telltale.init(service="b3", manifest=None, exporter=exporter)
    lookup("x")
    (span,) = finished_spans(exporter)
    assert span_attrs(span)[SRC] == "generated"
    uuid.UUID(span_attrs(span)[CONV])


def test_M01_T04_extra_env_session_and_invalid_explicit_ignored(monkeypatch, exporter) -> None:
    monkeypatch.setenv("TELLTALE_SESSION_ID", "env-sess")
    assert telltale.init(service="env", manifest=None, exporter=exporter)
    with telltale.session(""):
        lookup("x")
    (span,) = finished_spans(exporter)
    assert span_attrs(span)[CONV] == "env-sess"
    assert span_attrs(span)[SRC] == "env.TELLTALE_SESSION_ID"


def test_M01_T04_extra_asgi_middleware_x_session_id(started) -> None:
    async def app(scope, receive, send) -> None:
        lookup("in-request")

    wrapped = telltale.SessionMiddleware(app)
    scope = {"type": "http", "headers": [(b"x-session-id", b"req-77")]}
    asyncio.run(wrapped(scope, None, None))
    (span,) = finished_spans(started)
    assert span_attrs(span)[CONV] == "req-77"
    assert span_attrs(span)[SRC] == "header.x-session-id"
