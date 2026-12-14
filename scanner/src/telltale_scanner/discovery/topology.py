"""Topology mapper: entry points, agent loops, handoffs, sub-agents and the session source.

Session source (first match wins, LLD "Session resolver"): framework-native ID (LangGraph
``thread_id``, OpenAI Agents trace ``group_id``, Claude Agent SDK ``session_id``) → request
context (``X-Session-Id`` / ``telltale.session()``) → ``generated`` (UUID per run).
"""

from __future__ import annotations

import ast
import tomllib

from telltale_core.models import AgentReport
from telltale_scanner.discovery.common import DiscoveryContext, agent_report, match_sdk_call
from telltale_scanner.discovery.source import SourceFile, dotted

AGENT = "discover.topology"

SESSION_LANGGRAPH = "langgraph.thread_id"
SESSION_OPENAI_AGENTS = "openai_agents.group_id"
SESSION_CLAUDE_AGENT_SDK = "claude_agent_sdk.session_id"
SESSION_REQUEST = "request_context"
SESSION_GENERATED = "generated"


def _is_main_guard(node: ast.AST) -> bool:
    return (
        isinstance(node, ast.If)
        and isinstance(node.test, ast.Compare)
        and dotted(node.test.left) == "__name__"
        and any(
            isinstance(c, ast.Constant) and c.value == "__main__" for c in node.test.comparators
        )
    )


def _session_source(files: list[SourceFile]) -> tuple[str, str | None, int | None]:
    def first(pred) -> tuple[str | None, int | None]:
        for sf in files:
            for i, line in enumerate(sf.lines, 1):
                if pred(sf, line):
                    return sf.path, i
        return None, None

    if any(sf.imports_any("langgraph") for sf in files):
        f, ln = first(lambda sf, line: "thread_id" in line)
        if f:
            return SESSION_LANGGRAPH, f, ln
    if any(sf.imports_any("agents") for sf in files):
        f, ln = first(lambda sf, line: sf.imports_any("agents") and "group_id" in line)
        if f:
            return SESSION_OPENAI_AGENTS, f, ln
    if any(sf.imports_any("claude_agent_sdk") for sf in files):
        f, ln = first(lambda sf, line: "session_id" in line)
        return SESSION_CLAUDE_AGENT_SDK, f, ln
    f, ln = first(lambda sf, line: "x-session-id" in line.lower() or "telltale.session(" in line)
    if f:
        return SESSION_REQUEST, f, ln
    return SESSION_GENERATED, None, None


def run(ctx: DiscoveryContext) -> AgentReport:
    idx = ctx.index
    files = idx.code_files()
    with agent_report(AGENT, {"files": len(files)}) as rb:
        # entry points
        for sf in files:
            for node in sf.tree.body:
                if _is_main_guard(node):
                    rb.find("entry_point", sf, node.lineno, "__main__", how="__main__ guard")
        text = idx.read_text("pyproject.toml")
        if text:
            try:
                scripts = tomllib.loads(text).get("project", {}).get("scripts", {})
            except tomllib.TOMLDecodeError:
                scripts = {}
            for name, target in scripts.items():
                rb.find("entry_point", "pyproject.toml", None, str(target), how="script", name=name)
        # loops containing a model call, handoffs, sub-agents
        for sf in files:
            llm_lines = {c.line for c in sf.calls if match_sdk_call(sf, c)}
            for node in ast.walk(sf.tree):
                if isinstance(node, ast.For | ast.While | ast.AsyncFor):
                    end = node.end_lineno or node.lineno
                    inner = sorted(ln for ln in llm_lines if node.lineno <= ln <= end)
                    # loops calling helpers that call models are found via the call graph:
                    # any call inside the loop to a function that makes a model call
                    if inner or _calls_model_helper(sf, node, llm_lines):
                        rb.find(
                            "loop", sf, node.lineno, sf.symbol_path(node.lineno), model_calls=inner
                        )
                if isinstance(node, ast.Call) and dotted(node.func).split(".")[-1] == "Agent":
                    name = sf.assigned_name(node.lineno) or sf.symbol_path(node.lineno)
                    handoffs = next(
                        (kw.value for kw in node.keywords if kw.arg == "handoffs"), None
                    )
                    rb.find("sub_agent", sf, node.lineno, name)
                    if isinstance(handoffs, ast.List | ast.Tuple) and handoffs.elts:
                        targets = [dotted(e) or ast.unparse(e) for e in handoffs.elts]
                        rb.find(
                            "handoff",
                            sf,
                            node.lineno,
                            name,
                            confidence=0.95,
                            position="junction",
                            layer="L2",
                            targets=targets,
                        )
                        rb.act("mark_endpoint", f"handoff {name} → {', '.join(targets)}", sf.path)
            for sym in sf.functions():
                last = sym.qualname.rsplit(".", 1)[-1]
                if last.startswith(("transfer_to_", "handoff_to_")):
                    rb.find(
                        "handoff",
                        sf,
                        sym.lineno,
                        sym.qualname,
                        confidence=0.85,
                        position="junction",
                        layer="L3",
                        targets=[last.split("_to_", 1)[1]],
                    )
        source, file, line = _session_source(files)
        rb.find("session_source", file, line, None, session=source)
        rb.act("detect_session", f"session source {source}", file)
    return rb.report


def _calls_model_helper(sf: SourceFile, loop: ast.AST, llm_lines: set[int]) -> bool:
    helpers = {
        s.qualname.rsplit(".", 1)[-1]
        for s in sf.functions()
        if any(s.lineno <= ln <= s.end_lineno for ln in llm_lines)
    }
    for n in ast.walk(loop):
        if isinstance(n, ast.Call):
            name = dotted(n.func).rsplit(".", 1)[-1]
            if name in helpers or name in {"generate", "complete", "invoke", "chat", "step"}:
                return True
    return False
