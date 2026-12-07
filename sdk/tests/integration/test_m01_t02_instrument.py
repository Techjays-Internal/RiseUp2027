"""M01-T02: auto-instrumentation of provider SDKs and frameworks (L1, L2).

All calls go to the in-process mock model server (offline).
"""

from __future__ import annotations

import logging
import sys
from typing import Annotated, TypedDict

import anthropic
import openai
import pytest
from langchain_core.messages import AnyMessage
from langchain_core.tools import tool
from langchain_openai import ChatOpenAI
from langgraph.graph import START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode, tools_condition

import telltale
from telltale import _instrument
from telltale.testing import Reply, ToolCall, finished_spans, span_attrs

pytestmark = pytest.mark.integration


def _openai(srv) -> openai.OpenAI:
    return openai.OpenAI(base_url=srv.openai_base_url, api_key="test-key", max_retries=0)


def _anthropic(srv) -> anthropic.Anthropic:
    return anthropic.Anthropic(base_url=srv.anthropic_base_url, api_key="test-key", max_retries=0)


def _llm_spans(spans):
    return [s for s in spans if span_attrs(s).get("telltale.event.type") == "llm_call"]


def test_M01_T02_G1_openai_call_gives_llm_call_span(exporter, mock_server) -> None:
    assert telltale.init(service="g1", manifest=None, exporter=exporter)
    mock_server.script(Reply(text="Your order shipped.", input_tokens=812, output_tokens=96))
    resp = _openai(mock_server).chat.completions.create(
        model="gpt-mock", messages=[{"role": "user", "content": "where is my order?"}]
    )
    assert resp.choices[0].message.content == "Your order shipped."
    (span,) = _llm_spans(finished_spans(exporter))
    a = span_attrs(span)
    assert a["telltale.capture.layer"] == "L1"
    assert a["gen_ai.provider.name"] == "openai"
    assert a["gen_ai.request.model"] == "gpt-mock"
    assert a["gen_ai.usage.input_tokens"] == 812
    assert a["gen_ai.usage.output_tokens"] == 96
    assert "where is my order?" in a["telltale.input"]


def test_M01_T02_G2_anthropic_call_includes_cache_tokens(exporter, mock_server) -> None:
    assert telltale.init(service="g2", manifest=None, exporter=exporter)
    mock_server.script(
        Reply(text="Hi.", input_tokens=120, output_tokens=7, cache_read=400, cache_write=50)
    )
    msg = _anthropic(mock_server).messages.create(
        model="claude-mock", max_tokens=64, messages=[{"role": "user", "content": "hello"}]
    )
    assert msg.content[0].text == "Hi."
    (span,) = _llm_spans(finished_spans(exporter))
    a = span_attrs(span)
    assert a["gen_ai.provider.name"] == "anthropic"
    assert a["gen_ai.request.model"] == "claude-mock"
    assert a["gen_ai.usage.input_tokens"] >= 120
    assert a["gen_ai.usage.output_tokens"] == 7
    assert a["telltale.usage.cache_read"] == 400
    assert a["telltale.usage.cache_write"] == 50


@tool
def search_orders(customer_id: str) -> str:
    """Look up a customer's past orders."""
    return f"orders for {customer_id}: #1001 shipped"


class State(TypedDict):
    messages: Annotated[list[AnyMessage], add_messages]


def _build_graph(srv):
    llm = ChatOpenAI(
        model="gpt-mock", base_url=srv.openai_base_url, api_key="test-key", max_retries=0
    ).bind_tools([search_orders])

    def agent(state: State) -> dict:
        return {"messages": [llm.invoke(state["messages"])]}

    g = StateGraph(State)
    g.add_node("agent", agent)
    g.add_node("tools", ToolNode([search_orders]))
    g.add_edge(START, "agent")
    g.add_conditional_edges("agent", tools_condition)
    g.add_edge("tools", "agent")
    return g.compile()


def _ancestors(span, by_id):
    out = []
    parent = span.parent
    while parent is not None and parent.span_id in by_id:
        p = by_id[parent.span_id]
        out.append(p)
        parent = p.parent
    return out


def test_M01_T02_G3_langgraph_nested_agent_llm_tool(exporter, mock_server) -> None:
    assert telltale.init(service="g3", manifest=None, exporter=exporter)
    mock_server.script(
        Reply(tool_calls=[ToolCall("search_orders", {"customer_id": "c-42"})]),
        Reply(text="Order #1001 has shipped."),
    )
    graph = _build_graph(mock_server)
    out = graph.invoke({"messages": [("user", "where is my order?")]})
    assert out["messages"][-1].content == "Order #1001 has shipped."
    spans = finished_spans(exporter)
    by_id = {s.context.span_id: s for s in spans}
    types = {s.name: span_attrs(s).get("telltale.event.type") for s in spans}
    llm = [s for s in spans if s.name == "ChatOpenAI"]
    tools = [s for s in spans if s.name == "search_orders"]
    assert len(llm) == 2 and len(tools) == 1, types
    root = [s for s in spans if s.parent is None or s.parent.span_id not in by_id]
    assert len(root) == 1 and root[0].name == "LangGraph"
    assert span_attrs(root[0])["telltale.event.type"] == "handoff"
    assert span_attrs(llm[0])["telltale.event.type"] == "llm_call"
    assert span_attrs(llm[0])["telltale.capture.layer"] == "L2"
    assert span_attrs(tools[0])["telltale.event.type"] == "tool_call"
    for s in (*llm, *tools):
        assert root[0] in _ancestors(s, by_id)
    assert llm[0].start_time < tools[0].start_time < llm[1].start_time


def _chunk_view(chunk) -> dict:
    data = chunk.model_dump()
    data.pop("id", None)
    data.pop("created", None)
    return data


def test_M01_T02_G4_streaming_chunks_unchanged_and_tokens_recorded(exporter, mock_server) -> None:
    def run() -> list[dict]:
        mock_server.script(Reply(text="streamed answer, in pieces", output_tokens=6))
        stream = _openai(mock_server).chat.completions.create(
            model="gpt-mock",
            messages=[{"role": "user", "content": "stream please"}],
            stream=True,
            stream_options={"include_usage": True},
        )
        return [_chunk_view(c) for c in stream]

    baseline = run()  # no Telltale
    assert telltale.init(service="g4", manifest=None, exporter=exporter)
    instrumented = run()
    assert instrumented == baseline
    (span,) = _llm_spans(finished_spans(exporter))
    a = span_attrs(span)
    assert a["gen_ai.usage.output_tokens"] == 6
    assert a["gen_ai.usage.input_tokens"] == baseline[-1]["usage"]["prompt_tokens"]
    assert "streamed answer" in a["telltale.output"]


def test_M01_T02_G4_extra_anthropic_stream(exporter, mock_server) -> None:
    assert telltale.init(service="g4b", manifest=None, exporter=exporter)
    mock_server.script(Reply(text="anthropic streaming text", input_tokens=30, output_tokens=5))
    with _anthropic(mock_server).messages.stream(
        model="claude-mock", max_tokens=64, messages=[{"role": "user", "content": "hi"}]
    ) as stream:
        text = "".join(stream.text_stream)
    assert text == "anthropic streaming text"
    (span,) = _llm_spans(finished_spans(exporter))
    assert span_attrs(span)["gen_ai.usage.output_tokens"] == 5


def test_M01_T02_B1_missing_instrumentor_warns_others_active(
    exporter, mock_server, monkeypatch, caplog
) -> None:
    caplog.set_level(logging.WARNING, logger="telltale")
    monkeypatch.setitem(sys.modules, "openinference.instrumentation.openai", None)
    assert telltale.init(service="b1", manifest=None, exporter=exporter)
    status = telltale.status()["instrumentors"]
    assert status["openai"] == "instrumentor missing"
    assert status["anthropic"] == "enabled"
    assert any("instrumentor is missing" in r.getMessage() for r in caplog.records)
    _anthropic(mock_server).messages.create(
        model="claude-mock", max_tokens=8, messages=[{"role": "user", "content": "x"}]
    )
    _openai(mock_server).chat.completions.create(
        model="gpt-mock", messages=[{"role": "user", "content": "y"}]
    )
    providers = [
        span_attrs(s)["gen_ai.provider.name"] for s in _llm_spans(finished_spans(exporter))
    ]
    assert providers == ["anthropic"]


def test_M01_T02_B2_http_500_marks_error_and_propagates(exporter, mock_server) -> None:
    def call() -> openai.InternalServerError:
        mock_server.script(Reply(status=500, error="upstream exploded"))
        with pytest.raises(openai.InternalServerError) as info:
            _openai(mock_server).chat.completions.create(
                model="gpt-mock", messages=[{"role": "user", "content": "boom"}]
            )
        return info.value

    baseline = call()
    assert telltale.init(service="b2", manifest=None, exporter=exporter)
    err = call()
    assert type(err) is type(baseline)
    assert err.status_code == baseline.status_code == 500
    assert str(err) == str(baseline)
    spans = finished_spans(exporter)
    (span,) = [s for s in spans if span_attrs(s).get("telltale.capture.layer") == "L1"]
    assert span.status.status_code.name == "ERROR"


def test_M01_T02_B3_unsupported_version_skipped(exporter, mock_server, monkeypatch, caplog) -> None:
    from openinference.instrumentation.openai import OpenAIInstrumentor

    caplog.set_level(logging.WARNING, logger="telltale")
    monkeypatch.setattr(
        OpenAIInstrumentor, "instrumentation_dependencies", lambda self: ("openai >= 999.0",)
    )
    assert telltale.init(service="b3", manifest=None, exporter=exporter)
    assert telltale.status()["instrumentors"]["openai"].startswith("unsupported version")
    assert any("unsupported library version" in r.getMessage() for r in caplog.records)
    resp = _openai(mock_server).chat.completions.create(
        model="gpt-mock", messages=[{"role": "user", "content": "still works"}]
    )
    assert resp.choices[0].message.content.startswith("ok:")
    assert _llm_spans(finished_spans(exporter)) == []


def test_M01_T02_extra_detector_and_extras_cover_registry() -> None:
    """Every registry entry has a matching optional extra in sdk/pyproject.toml."""
    import tomllib
    from pathlib import Path

    pyproject = Path(__file__).resolve().parents[2] / "pyproject.toml"
    extras = tomllib.loads(pyproject.read_text())["project"]["optional-dependencies"]
    for spec in _instrument.REGISTRY:
        assert spec.extra in extras, spec
        dist = spec.module.replace(".", "-").replace("_", "-")
        assert any(dist in dep for dep in extras[spec.extra]), (spec, extras[spec.extra])
    found = {s.library for s in _instrument.detect()}
    assert {"openai", "anthropic", "langchain_core"} <= found


def test_M01_T02_extra_endpoint_header_on_model_requests(exporter, mock_server) -> None:
    assert telltale.init(service="hdr", manifest=None, exporter=exporter)
    with telltale.session("s-hdr"):
        _openai(mock_server).chat.completions.create(
            model="gpt-mock", messages=[{"role": "user", "content": "hdr"}]
        )
    headers = {k.lower(): v for k, v in mock_server.requests[-1].headers.items()}
    assert headers["x-telltale-endpoint"] == "unfitted"
    assert headers["x-session-id"] == "s-hdr"


def test_M01_T02_extra_one_llm_span_per_framework_model_call(exporter, mock_server) -> None:
    """ChatOpenAI wraps the openai SDK: only the L2 span is exported, with tokens."""
    assert telltale.init(service="dedup", manifest=None, exporter=exporter)
    mock_server.script(Reply(text="a", input_tokens=11, output_tokens=3))
    llm = ChatOpenAI(model="gpt-mock", base_url=mock_server.openai_base_url, api_key="k")
    assert llm.invoke("hi").content == "a"
    mock_server.script(Reply(text="streamed", input_tokens=5, output_tokens=2))
    assert "".join(c.content for c in llm.stream("hi")) == "streamed"
    spans = _llm_spans(finished_spans(exporter))
    assert [s.name for s in spans] == ["ChatOpenAI", "ChatOpenAI"]
    assert span_attrs(spans[0])["gen_ai.usage.input_tokens"] == 11
    assert span_attrs(spans[0])["gen_ai.usage.output_tokens"] == 3
    # raw openai calls outside LangChain are still captured at L1
    _openai(mock_server).chat.completions.create(
        model="gpt-mock", messages=[{"role": "user", "content": "raw"}]
    )
    layers = [span_attrs(s)["telltale.capture.layer"] for s in _llm_spans(finished_spans(exporter))]
    assert layers == ["L2", "L2", "L1"]
