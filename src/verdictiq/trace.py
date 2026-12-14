"""Step-by-step trace: every node, LLM call and tool call becomes one JSONL line in runs/<run_id>.jsonl.

A Rich printer can be attached so the demo shows the trace live next to the output.
"""
from __future__ import annotations

import json
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Literal

from pydantic import BaseModel, Field
from rich.console import Console
from rich.table import Table

from .config import RUNS_DIR

MAX_FIELD_CHARS = 400

EventKind = Literal["run_start", "node", "llm_call", "tool_call", "decision", "error", "run_end",
                     "tool_error", "retry", "budget_stop", "guard",
                     "run_paused", "run_resumed", "approval", "action", "weaken"]


def truncate(value: Any, limit: int = MAX_FIELD_CHARS) -> Any:
    """Keep trace lines small: long strings / structures are cut with a marker."""
    if value is None:
        return None
    text = value if isinstance(value, str) else json.dumps(value, default=str)
    if len(text) <= limit:
        return value if isinstance(value, (str, int, float, bool)) else json.loads(text)
    return text[:limit] + f"... [+{len(text) - limit} chars]"


class TraceEvent(BaseModel):
    run_id: str
    seq: int
    ts: str
    kind: EventKind
    node: str
    name: str = ""                # action / tool / purpose
    input: Any = None
    output: Any = None
    tokens_in: int = 0
    tokens_out: int = 0
    latency_ms: float = 0.0
    cost_usd: float = 0.0
    error: str | None = None
    meta: dict[str, Any] = Field(default_factory=dict)


class Tracer:
    def __init__(self, run_id: str | None = None, runs_dir: Path = RUNS_DIR,
                 on_event: Callable[[TraceEvent], None] | None = None, write: bool = True, append: bool = False):
        """append=True continues an existing trace file (a resumed run): earlier events are loaded, seq continues,
        and elapsed_ms starts from the active_ms recorded by the last run_paused event."""
        self.run_id = run_id or datetime.now().strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6]
        self.events: list[TraceEvent] = []
        self.on_event = on_event
        self.path: Path | None = None
        self._prior_active_ms = 0.0
        if write:
            runs_dir.mkdir(parents=True, exist_ok=True)
            self.path = runs_dir / f"{self.run_id}.jsonl"
            if append and self.path.is_file():
                self.events = load_trace(self.path)
            else:
                self.path.write_text("", encoding="utf-8")
        paused = next((e for e in reversed(self.events) if e.kind == "run_paused"), None)
        if paused is not None:
            self._prior_active_ms = float(paused.meta.get("active_ms", 0.0) or 0.0)
        self._t0 = time.perf_counter()

    def emit(self, kind: EventKind, node: str, name: str = "", *, input: Any = None, output: Any = None,
             tokens_in: int = 0, tokens_out: int = 0, latency_ms: float = 0.0, cost_usd: float = 0.0,
             error: str | None = None, **meta: Any) -> TraceEvent:
        ev = TraceEvent(
            run_id=self.run_id, seq=len(self.events) + 1,
            ts=datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
            kind=kind, node=node, name=name, input=truncate(input), output=truncate(output),
            tokens_in=tokens_in, tokens_out=tokens_out, latency_ms=round(latency_ms, 1),
            cost_usd=round(cost_usd, 6), error=error, meta=meta,
        )
        self.events.append(ev)
        if self.path:
            with self.path.open("a", encoding="utf-8") as fh:
                fh.write(ev.model_dump_json() + "\n")
        if self.on_event:
            self.on_event(ev)
        return ev

    # --- totals -----------------------------------------------------------------
    @property
    def tokens(self) -> int:
        return sum(e.tokens_in + e.tokens_out for e in self.events)

    @property
    def tokens_in(self) -> int:
        return sum(e.tokens_in for e in self.events)

    @property
    def tokens_out(self) -> int:
        return sum(e.tokens_out for e in self.events)

    @property
    def cost_usd(self) -> float:
        return round(sum(e.cost_usd for e in self.events), 6)

    @property
    def llm_calls(self) -> int:
        return sum(1 for e in self.events if e.kind == "llm_call")

    @property
    def elapsed_ms(self) -> float:
        """Active time: earlier sessions (from the last run_paused) plus this session. Approval wait is excluded."""
        return round(self._prior_active_ms + (time.perf_counter() - self._t0) * 1000, 1)

    def count(self, kind: str) -> int:
        return sum(1 for e in self.events if e.kind == kind)


# --- Rich live printer ------------------------------------------------------------
_KIND_STYLE = {
    "run_start": "bold cyan", "node": "cyan", "llm_call": "magenta", "tool_call": "yellow",
    "decision": "green", "error": "bold red", "run_end": "bold cyan",
    "tool_error": "red", "retry": "yellow", "budget_stop": "red", "guard": "magenta",
    "approval": "bold", "action": "bold", "run_paused": "dim", "run_resumed": "dim", "weaken": "bold red",
}


def _detail(e: TraceEvent) -> str:
    """One-line detail for the harness event kinds; falls back to output / error."""
    m = e.meta
    if e.kind == "tool_error":
        return f"{m.get('error_type', 'error')}: {e.error or ''}"
    if e.kind == "retry":
        return f"{e.name} attempt {m.get('attempt', '?')} backoff {float(m.get('backoff_ms', 0) or 0):.0f} ms"
    if e.kind == "budget_stop":
        return f"cap {m.get('cap', e.name)} value {m.get('value', '?')} limit {m.get('limit', '?')}"
    if e.kind == "approval" and e.name == "requested":
        return f"hold proposed: {m.get('disputed_amount', '?')} {m.get('currency', '')}".rstrip()
    if e.kind == "action" and e.name == "skipped":
        return f"no hold: {m.get('reason', '?')}"
    if e.kind == "approval":
        return f"{e.name} by {m.get('by', '?')}" + (f": {m['reason']}" if m.get("reason") else "")
    if e.kind == "action":
        return f"{m.get('decision', '')} -> {m.get('path', '')}"
    if e.kind == "run_paused":
        return f"awaiting approval · active {float(m.get('active_ms', 0) or 0):.0f} ms"
    if e.kind == "run_resumed":
        return "resumed"
    return e.error or (e.output if isinstance(e.output, str) else json.dumps(e.output, default=str) if e.output is not None else "")


def rich_printer(console: Console) -> Callable[[TraceEvent], None]:
    """Print one compact line per trace event (used by `run` for the live demo view)."""
    def _print(ev: TraceEvent) -> None:
        style = _KIND_STYLE.get(ev.kind, "white")
        parts = [f"[dim]{ev.seq:>3}[/dim]", f"[{style}]{ev.kind:<9}[/{style}]", f"[bold]{ev.node:<12}[/bold]"]
        if ev.name:
            parts.append(ev.name)
        if ev.tokens_in or ev.tokens_out:
            parts.append(f"[magenta]{ev.tokens_in}+{ev.tokens_out} tok[/magenta]")
        if ev.latency_ms:
            parts.append(f"[dim]{ev.latency_ms:.0f} ms[/dim]")
        if ev.error:
            parts.append(f"[red]{ev.error}[/red]")
        elif ev.kind in ("decision", "tool_call") and ev.output is not None:
            out = ev.output if isinstance(ev.output, str) else json.dumps(ev.output, default=str)
            parts.append(f"[dim]→ {out[:140]}[/dim]")
        console.print("  ".join(parts), highlight=False)
    return _print


def load_trace(path: Path) -> list[TraceEvent]:
    return [TraceEvent.model_validate_json(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def trace_table(events: list[TraceEvent]) -> Table:
    table = Table(title=f"Trace {events[0].run_id if events else ''}", show_lines=False)
    for col in ("#", "kind", "node", "name", "tokens", "ms", "cost $", "output / error"):
        if col == "kind":  # keep event kinds whole (run_resumed, budget_stop) on narrow terminals
            table.add_column(col, no_wrap=True, min_width=11)
        else:
            table.add_column(col, overflow="fold")
    for e in events:
        out = _detail(e)
        table.add_row(str(e.seq), e.kind, e.node, e.name, f"{e.tokens_in}+{e.tokens_out}" if (e.tokens_in or e.tokens_out) else "",
                      f"{e.latency_ms:.0f}" if e.latency_ms else "", f"{e.cost_usd:.4f}" if e.cost_usd else "", str(out)[:160],
                      style=_KIND_STYLE.get(e.kind) if e.kind not in ("node", "run_start", "run_end", "llm_call",
                                                                       "tool_call", "decision") else None)
    return table


# --- per-node cost / latency -------------------------------------------------------
NODE_COST_KEYS = ("calls", "llm_calls", "tool_calls", "tokens", "cost_usd", "ms")


def node_costs(events: list[TraceEvent]) -> list[dict[str, Any]]:
    """Aggregate one trace into per-node rows: node, calls (node executions), llm_calls, tool_calls, tokens,
    cost_usd (sum of the node's LLM calls) and ms (sum of the node's wall time; it includes its LLM calls).
    Graph-level events (run_start / run_end / weaken) are left out. Rows follow first-seen node order."""
    rows: dict[str, dict[str, Any]] = {}
    for e in events:
        if e.node == "graph":
            continue
        r = rows.setdefault(e.node, {"node": e.node, **{k: 0 for k in NODE_COST_KEYS}})
        if e.kind == "node":
            r["calls"] += 1
            r["ms"] += e.latency_ms
        elif e.kind == "llm_call":
            r["llm_calls"] += 1
        elif e.kind == "tool_call":
            r["tool_calls"] += 1
        r["tokens"] += e.tokens_in + e.tokens_out
        r["cost_usd"] += e.cost_usd
    for r in rows.values():
        r["cost_usd"], r["ms"] = round(r["cost_usd"], 6), round(r["ms"], 1)
    return list(rows.values())


def sum_node_costs(per_case: list[list[dict[str, Any]]]) -> list[dict[str, Any]]:
    """Sum `node_costs` rows across cases (e.g. a whole eval run), keeping first-seen node order."""
    total: dict[str, dict[str, Any]] = {}
    for rows in per_case:
        for r in rows:
            t = total.setdefault(r["node"], {"node": r["node"], **{k: 0 for k in NODE_COST_KEYS}})
            for k in NODE_COST_KEYS:
                t[k] += r.get(k, 0)
    for t in total.values():
        t["cost_usd"], t["ms"] = round(t["cost_usd"], 6), round(t["ms"], 1)
    return list(total.values())


def node_cost_markdown(rows: list[dict[str, Any]]) -> list[str]:
    """Markdown table lines for `node_costs` / `sum_node_costs` rows."""
    out = ["| node | calls | LLM calls | tool calls | tokens | cost $ | ms |", "|---|---|---|---|---|---|---|"]
    out += [f"| {r['node']} | {r['calls']} | {r['llm_calls']} | {r['tool_calls']} | {r['tokens']} | "
            f"{r['cost_usd']:.4f} | {r['ms']:.0f} |" for r in rows]
    return out
