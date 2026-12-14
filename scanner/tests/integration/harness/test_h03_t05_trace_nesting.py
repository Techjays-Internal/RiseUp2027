"""H03-T05 (per-step trace): Telltale's own model-call spans nest under their LangGraph node
span and carry the scan ID as their session, even though naming runs in worker threads."""

from __future__ import annotations

from pathlib import Path

import pytest

from telltale_scanner.graph import init_self_tracing, run_scan
from telltale_scanner.testing import settings_for

pytestmark = pytest.mark.usefixtures("quiet_sdk")


@pytest.fixture
def spans():
    otel = pytest.importorskip("opentelemetry.sdk.trace")
    from opentelemetry import trace
    from opentelemetry.sdk.trace.export import SimpleSpanProcessor
    from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

    if not init_self_tracing():
        pytest.skip("telltale SDK not installed")
    provider = trace.get_tracer_provider()
    if not isinstance(provider, otel.TracerProvider):
        pytest.skip("no SDK tracer provider")
    exporter = InMemorySpanExporter()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    yield exporter
    exporter.clear()


def test_H03_T05_extra_chat_spans_nest_under_name_node_with_scan_session(
    golden_git, work_dir: Path, fake_claude, spans
) -> None:
    s = settings_for(work_dir, model="claude-code/sonnet", naming_batch_size=1, naming_parallel=3)
    res = run_scan(golden_git("shell_agent"), settings=s, scan_id="sc_nest01")
    finished = [sp for sp in spans.get_finished_spans() if sp.attributes]
    by_id = {sp.context.span_id: sp for sp in spans.get_finished_spans()}
    name_node = next(sp for sp in spans.get_finished_spans() if sp.name == "scanner.name")
    chats = [
        sp
        for sp in finished
        if sp.name.startswith("chat claude-code/")
        and sp.attributes.get("telltale.event.type") == "llm_call"
    ]
    naming_calls = [c for c in res.runner.calls if c.purpose == "naming"]
    assert len(naming_calls) >= 2  # several batches, run on worker threads
    named_chats = [c for c in chats if c.parent and c.parent.span_id == name_node.context.span_id]
    assert len(named_chats) == len(naming_calls)
    for c in named_chats:
        assert c.context.trace_id == name_node.context.trace_id
        assert c.attributes.get("gen_ai.conversation.id") == "sc_nest01"
    assert name_node.attributes.get("gen_ai.conversation.id") == "sc_nest01"
    # the node span itself sits under the run's root span
    root = by_id.get(name_node.parent.span_id) if name_node.parent else None
    assert root is not None and root.name == "scanner.scan"
