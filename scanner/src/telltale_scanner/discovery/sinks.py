"""Sink mapper: where data leaves the agent (HTTP, DB writes, file writes, subprocess).

tree-sitter call rules (``common.classify_sink``) unioned with semgrep sink rules
(``rules/sinks.yml``). The aggregator decides which sinks become endpoints.
"""

from __future__ import annotations

from telltale_core.models import AgentReport
from telltale_scanner.discovery.common import DiscoveryContext, agent_report, classify_sink

AGENT = "discover.sinks"
SINK_POSITION = {
    "network": "outlet",
    "shell": "outlet",
    "file_write": "outlet",
    "file_read": "inlet",
    "db_write": "outlet",
}


def run(ctx: DiscoveryContext) -> AgentReport:
    idx = ctx.index
    with agent_report(AGENT, {"files": len(idx.sources), "semgrep": ctx.semgrep_enabled}) as rb:
        seen: dict[tuple[str, int], dict] = {}
        for sf in idx.code_files():
            for call in sf.calls:
                sink = classify_sink(sf, call)
                if sink:
                    seen[(sf.path, call.line)] = {
                        "sink": sink,
                        "engines": ["tree-sitter"],
                        "callee": call.func.replace("\n", "")[:120],
                    }
        results, error = ctx.semgrep_results()
        if error:
            rb.error(f"semgrep: {error}")
        for r in results:
            if not r["rule"].startswith("telltale.sink.") or r["path"] not in idx.sources:
                continue
            entry = seen.setdefault(
                (r["path"], r["line"]),
                {"sink": r["metadata"].get("sink", "network"), "engines": [], "callee": ""},
            )
            if "semgrep" not in entry["engines"]:
                entry["engines"].append("semgrep")
        for (path, line), e in sorted(seen.items()):
            sf = idx.sources[path]
            rb.find(
                "sink",
                sf,
                line,
                sf.symbol_path(line),
                confidence=0.9 if len(e["engines"]) > 1 else 0.8,
                sink=e["sink"],
                position=SINK_POSITION[e["sink"]],
                engines=e["engines"],
                callee=e["callee"],
            )
    return rb.report
