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

EventKind = Literal["run_start", "node", "llm_call", "tool_call", "decision", "error", "run_end"]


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
                 on_event: Callable[[TraceEvent], None] | None = None, write: bool = True):
        self.run_id = run_id or datetime.now().strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6]
        self.events: list[TraceEvent] = []
        self.on_event = on_event
        self.path: Path | None = None
        if write:
            runs_dir.mkdir(parents=True, exist_ok=True)
            self.path = runs_dir / f"{self.run_id}.jsonl"
            self.path.write_text("", encoding="utf-8")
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
        return round((time.perf_counter() - self._t0) * 1000, 1)


# --- Rich live printer ------------------------------------------------------------
_KIND_STYLE = {
    "run_start": "bold cyan", "node": "cyan", "llm_call": "magenta", "tool_call": "yellow",
    "decision": "green", "error": "bold red", "run_end": "bold cyan",
}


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
        table.add_column(col, overflow="fold")
    for e in events:
        out = e.error or (e.output if isinstance(e.output, str) else json.dumps(e.output, default=str) if e.output is not None else "")
        table.add_row(str(e.seq), e.kind, e.node, e.name, f"{e.tokens_in}+{e.tokens_out}" if (e.tokens_in or e.tokens_out) else "",
                      f"{e.latency_ms:.0f}" if e.latency_ms else "", f"{e.cost_usd:.4f}" if e.cost_usd else "", str(out)[:160])
    return table
