"""Session-grouping probe (M14-T03-B3). Runs the real SDK in this (fresh) process and prints
``{"spans", "correct", "accuracy"}`` as JSON: the share of captured tool spans whose session
(``gen_ai.conversation.id``) is the one they belong to.

Sessions exercised: two LangGraph conversations (``thread_id`` t-A / t-B) interleaved, an
explicit ``telltale.session("s-explicit")`` block, and the env session for code outside both.
``--skip-resolver`` is the weakened system: the SDK's session resolver is bypassed, so every
span gets the per-run generated ID.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
from typing import TypedDict

CONV = "gen_ai.conversation.id"


def main(argv: list[str]) -> int:
    os.environ["TELLTALE_SESSION_ID"] = "s-env"
    os.environ["TELLTALE_COMMIT"] = "evalsha"
    os.chdir(tempfile.mkdtemp(prefix="tt-session-probe-"))
    from langgraph.graph import END, START, StateGraph  # noqa: PLC0415
    from opentelemetry.sdk.trace.export.in_memory_span_exporter import (  # noqa: PLC0415
        InMemorySpanExporter,
    )

    import telltale  # noqa: PLC0415
    from telltale import _session  # noqa: PLC0415
    from telltale.testing import finished_spans, span_attrs  # noqa: PLC0415

    exporter = InMemorySpanExporter()
    assert telltale.init(service="session-probe", manifest=None, exporter=exporter)
    if "--skip-resolver" in argv:
        _session.current = lambda: (_session._run.generated, "generated")  # noqa: SLF001

    @telltale.capture(kind="tool")
    def lookup(expect: str, step: int) -> str:
        return f"{expect}:{step}"

    class S(TypedDict):
        expect: str
        step: int

    def node(state: S) -> dict:
        lookup(state["expect"], state["step"])
        return {}

    g = StateGraph(S)
    g.add_node("n", node)
    g.add_edge(START, "n")
    g.add_edge("n", END)
    graph = g.compile()

    for step in range(3):
        for tid in ("t-A", "t-B"):
            graph.invoke({"expect": tid, "step": step}, {"configurable": {"thread_id": tid}})
        with telltale.session("s-explicit"):
            lookup("s-explicit", step)
        lookup("s-env", step)

    spans = [s for s in finished_spans(exporter) if "telltale.input" in span_attrs(s)]
    tool_spans = [s for s in spans if s.name and "lookup" in s.name]
    correct = 0
    for s in tool_spans:
        attrs = span_attrs(s)
        expect = attrs["telltale.input"].split("'")[1] if "'" in attrs["telltale.input"] else ""
        if not expect:
            expect = json.loads(attrs["telltale.input"]).get("expect", "")
        correct += attrs.get(CONV) == expect
    n = len(tool_spans)
    print(json.dumps({"spans": n, "correct": correct, "accuracy": correct / n if n else 0.0}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
