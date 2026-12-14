"""In-app request tracing: which agent the orchestrator picked, and which services it used.

LangSmith keeps the full low-level trace. This module keeps a small, readable trace per
request in memory so the /trace page can draw it (and the store page can show live progress).

A trace is a flat list of spans (id, parent, kind, name, start/end, details). The spans are
filled in by app/trace_callback.py (LangGraph events) and by app/main.py (card button clicks).

Span kinds:
    request       one shopper message (or one card button click)
    orchestrator  the planner (splits the message into steps, one specialist each)
    agent         a specialist agent (discovery, orders, support, general)
    llm           a model call
    tool          an agent tool call
    mcp           the MCP request behind a tool call
    ui            MCP Apps: a tool result linked to a ui:// card, the store page rendering
                  that card (reported by the page), and card button clicks
    harness       a harness part acting: field `harness` = plan · tools · context · memory · budget · guardrail,
                  `outcome` = pass · acted · retry · blocked · fail · stop (app/harness.py mark())
    eval          anything tagged "eval", or a check added with add_check(kind="eval") (Week 3)

Harness and eval steps can also record a pass/fail check directly:
    add_check(trace, "harness", "confirm before checkout", passed=True, detail="shopper said yes")
"""

import json
import os
import time
import uuid
from collections import OrderedDict
from functools import lru_cache
from typing import Any

MAX_TRACES = 200
TRACE_DIR = os.getenv("TRACE_DIR", "traces")  # every finished trace is also saved here as JSON ("" = off)


def _now() -> float:
    return time.time() * 1000  # ms


def _short(value: Any, limit: int = 1500) -> Any:
    """Keep payloads small enough to show in the browser."""
    text = value if isinstance(value, str) else repr(value)
    return text if len(text) <= limit else text[:limit] + " …"


class Trace:
    def __init__(self, trace_id: str, kind: str, message: str, session_id: str = ""):
        self.id = trace_id
        self.kind = kind  # "chat", "card" or "consolidation" (background memory work)
        self.session_id = session_id
        self.message = message
        self.started = _now()
        self.ended: float | None = None
        self.status = "running"
        self.intent: str | None = None
        self.reply: str | None = None
        self.langsmith_run_id: str | None = None  # set for agent turns: the same run in LangSmith
        self.error: str | None = None
        self.plan: list[str] | None = None  # the planner's steps (specialist names), in order
        self.budget: str | None = None  # budget use at the end of the turn
        self.spans: list[dict] = []
        self.root = self.add_span(None, "request", {"chat": "Shopper message", "consolidation": "Memory consolidation"}
                                  .get(kind, "Card action"),
                                  input=message)

    def add_span(self, parent: str | None, kind: str, name: str, **fields: Any) -> str:
        span = {"id": uuid.uuid4().hex[:12], "parent": parent, "kind": kind, "name": name,
                "start": _now(), "end": None, "status": "running", **fields}
        self.spans.append(span)
        return span["id"]

    def innermost(self, kinds: tuple[str, ...]) -> str | None:
        """The most recently started span of one of these kinds that is still running (a harness span's parent)."""
        for s in reversed(self.spans):
            if s["end"] is None and s["kind"] in kinds:
                return s["id"]
        return None

    def end_span(self, span_id: str, status: str = "ok", **fields: Any) -> None:
        for s in self.spans:
            if s["id"] == span_id:
                s.update(end=_now(), status=status, **fields)
                return

    def record(self, parent: str | None, kind: str, name: str, start: float, end: float,
               status: str = "ok", **fields: Any) -> str:
        """Add a span that already happened (e.g. timed by the browser), with its own start and end."""
        span_id = self.add_span(parent, kind, name, **fields)
        self.spans[-1].update(start=start, end=end, status=status)
        return span_id

    def finish(self, status: str = "ok", reply: str | None = None, error: str | None = None) -> None:
        self.ended, self.status, self.reply, self.error = _now(), status, reply, error
        self.end_span(self.root, status, output=reply or error)
        for s in self.spans:  # close anything left open (e.g. after an error)
            if s["end"] is None:
                s.update(end=self.ended, status=status)
        self.save()

    def save(self) -> None:
        if not TRACE_DIR:
            return
        try:
            os.makedirs(TRACE_DIR, exist_ok=True)
            with open(os.path.join(TRACE_DIR, f"{self.id}.json"), "w") as f:
                json.dump(self.full(), f, indent=1, default=str)
        except OSError:
            pass  # tracing must never break a request

    def _agent_of(self, span: dict) -> str | None:
        by_id = {s["id"]: s for s in self.spans}
        cur = by_id.get(span["parent"])
        while cur:
            if cur["kind"] == "agent":
                return cur.get("agent") or cur["name"]
            cur = by_id.get(cur["parent"])
        return None

    def summary(self) -> dict:
        llm = [s for s in self.spans if s["kind"] == "llm"]
        running = [s for s in self.spans if s["end"] is None and s["kind"] != "request"]
        return {
            "id": self.id, "kind": self.kind, "session_id": self.session_id, "message": self.message,
            "started": self.started, "ended": self.ended, "status": self.status, "intent": self.intent,
            "duration_ms": round((self.ended or _now()) - self.started),
            "agents": sorted({s["name"] for s in self.spans if s["kind"] == "agent"}),
            "tools": [s["name"] for s in self.spans if s["kind"] == "tool"],
            "llm_calls": len(llm),
            "llm_ms": round(sum((s["end"] or _now()) - s["start"] for s in llm)),
            "tokens": sum((s.get("tokens") or {}).get("total", 0) for s in llm),
            "cost": round(sum(s.get("cost") or 0 for s in llm), 6),
            "plan": self.plan, "budget": self.budget,
            "harness": self.harness_summary(),
            "gate": next((s.get("used") for s in self.spans if s.get("memory") == "gate"), None),
            "cache_read": sum((s.get("tokens") or {}).get("cache_read", 0) for s in llm),
            "tool_calls": [{"tool": s["name"], "agent": self._agent_of(s), "status": s["status"]}
                           for s in self.spans if s["kind"] == "tool"],
            "checks": [{"kind": s["kind"], "name": s["name"], "status": s["status"], "harness": s.get("harness"),
                        "outcome": s.get("outcome"), "detail": _short(s.get("output") or "", 300)}
                       for s in self.spans if s["kind"] in ("harness", "eval") and s["end"] is not None],
            "langsmith_url": self.langsmith_url,
            "active": {"kind": running[-1]["kind"], "name": running[-1]["name"],
                       "agent": running[-1].get("agent") or self._agent_of(running[-1])} if running else None,
        }

    def harness_summary(self) -> dict:
        """Per harness part: how many times it acted this turn and its worst outcome."""
        rank = {"pass": 0, "acted": 1, "retry": 1, "blocked": 2, "fail": 3, "stop": 3}
        out: dict[str, dict] = {}
        for s in self.spans:
            if s["kind"] == "harness" and s.get("harness"):
                h = out.setdefault(s["harness"], {"label": s.get("label"), "count": 0, "outcome": "pass"})
                h["count"] += 1
                if rank.get(s.get("outcome"), 0) > rank.get(h["outcome"], 0):
                    h["outcome"] = s["outcome"]
        return out

    def full(self) -> dict:
        return {**self.summary(), "reply": self.reply, "error": self.error, "spans": self.spans}

    @property
    def langsmith_url(self) -> str | None:
        project = langsmith_project_url()
        run = self.langsmith_run_id
        return f"{project}?peek={run}&peeked_trace={run}" if project and run else None


@lru_cache(maxsize=1)
def langsmith_project_url() -> str | None:
    """The LangSmith project page (https://smith.langchain.com/o/<org>/projects/p/<project>), used to link
    each turn to its LangSmith run. LANGSMITH_PROJECT_URL wins (copy it from the browser); otherwise it is
    looked up once with the API key, which needs a personal key (tracing-only keys may not read projects)."""
    if os.getenv("LANGSMITH_TRACING") != "true":
        return None
    if url := os.getenv("LANGSMITH_PROJECT_URL", "").split("?")[0].rstrip("/"):
        return url
    try:
        from langsmith import Client
        client = Client()
        project = client.read_project(project_name=os.getenv("LANGSMITH_PROJECT", "default"))
        return f"{client._host_url}/o/{project.tenant_id}/projects/p/{project.id}"
    except Exception:  # noqa: BLE001
        return None


class TraceStore:
    def __init__(self) -> None:
        self.traces: OrderedDict[str, Trace] = OrderedDict()

    def start(self, kind: str, message: str, session_id: str = "", trace_id: str | None = None) -> Trace:
        trace = Trace(trace_id or uuid.uuid4().hex, kind, message, session_id)
        self.traces[trace.id] = trace
        while len(self.traces) > MAX_TRACES:
            self.traces.popitem(last=False)
        return trace

    def get(self, trace_id: str) -> Trace | None:
        return self.traces.get(trace_id)

    def recent(self, limit: int = 50) -> list[dict]:
        return [t.summary() for t in reversed(self.traces.values())][:limit]


traces = TraceStore()


def add_service_spans(trace: Trace, parent: str, artifact: dict) -> None:
    """Add the MCP request (and the UI card, if any) under a tool span, using timings the tool recorded."""
    mcp = artifact.get("mcp") or {}
    if mcp:
        span = trace.add_span(parent, "mcp", f"MCP tools/call · {mcp.get('tool')}", service=mcp.get("server"),
                              input=mcp.get("arguments"), start=mcp.get("start"))
        trace.end_span(span, "error" if mcp.get("is_error") else "ok", output=_short(mcp.get("text", ""), 800))
        for s in trace.spans:
            if s["id"] == span:
                s["end"] = mcp.get("end", s["end"])
    if artifact.get("resourceUri"):
        span = trace.add_span(parent, "ui", f"Result linked to card · {artifact['resourceUri'].rsplit('/', 1)[-1]}",
                              service="MCP Apps", resource=artifact["resourceUri"])
        trace.end_span(span)


def add_check(trace: Trace, kind: str, name: str, passed: bool, detail: str = "", parent: str | None = None) -> None:
    """Record a harness or eval check (pass/fail) on a trace, e.g. from a guard or a grader."""
    span = trace.add_span(parent or trace.root, kind, name)
    trace.end_span(span, "ok" if passed else "error", output=detail, check="pass" if passed else "fail")


def render(trace: dict) -> str:
    """The trace as indented text, one line per step (used by scripts/ask.py and the evals)."""
    spans, lines = trace["spans"], []
    children: dict[str | None, list[dict]] = {}
    for sp in spans:
        children.setdefault(sp["parent"], []).append(sp)

    def walk(parent: str | None, depth: int) -> None:
        for sp in sorted(children.get(parent, []), key=lambda x: x["start"] or 0):
            ms = round((sp["end"] or sp["start"]) - sp["start"]) if sp["start"] else 0
            extra = ""
            if sp["kind"] == "llm":
                t = sp.get("tokens") or {}
                calls = ", ".join(c["name"] for c in sp.get("tool_calls") or [])
                cached = f" (cache read {t['cache_read']})" if t.get("cache_read") else ""
                extra = (f" tokens in/out {t.get('input', 0)}/{t.get('output', 0)}{cached} ~${sp.get('cost') or 0:.4f}"
                         + (f" -> calls {calls}" if calls else ""))
            elif sp["kind"] in ("tool", "mcp"):
                extra = f" args={json.dumps(sp.get('input'), default=str)[:160]}"
            elif sp.get("routed_to"):
                extra = f" -> {sp['routed_to']}"
            status = "" if sp["status"] == "ok" else f" [{sp['status']}]"
            if sp["kind"] == "harness" and sp.get("harness"):
                icon = {"pass": "✓", "acted": "◆", "retry": "↻", "blocked": "■", "fail": "✗", "stop": "■"}.get(
                    sp.get("outcome"), "·")
                lines.append(f"{'  ' * depth}{icon} {sp.get('label', sp['harness']):<15} {sp['name']}")
                for detail in str(sp.get("output") or "").splitlines()[:6]:
                    lines.append(f"{'  ' * depth}    {detail[:150]}")
                walk(sp["id"], depth + 1)
                continue
            lines.append(f"{'  ' * depth}{sp['kind']:<12} {sp['name']}{extra}  ({ms} ms){status}")
            if sp["kind"] in ("tool", "llm") and sp.get("output"):
                out = str(sp["output"]).replace("\n", " ")
                lines.append(f"{'  ' * depth}  result: {out[:200]}")
            walk(sp["id"], depth + 1)

    walk(None, 0)
    lines.append(f"total {trace['duration_ms']} ms | {trace['llm_calls']} LLM calls ({trace.get('llm_ms', 0)} ms) | "
                 f"{trace['tokens']} tokens | ~${trace.get('cost', 0):.4f} | tools: {', '.join(trace['tools']) or 'none'}")
    if trace.get("harness"):
        lines.append("harness: " + " · ".join(f"{h['label']} ×{h['count']} ({h['outcome']})"
                                              for h in trace["harness"].values()))
    if trace.get("budget"):
        lines.append(f"budget: {trace['budget']}")
    return "\n".join(lines)
