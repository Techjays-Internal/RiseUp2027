"""Step-by-step run trace: every model call and tool call, with tokens and latency.

Writes JSON Lines to runs/<run_id>/trace.jsonl and (unless quiet) prints a live view to the console.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Callable

from rich.console import Console

_console = Console(highlight=False)


def _preview(text: Any, n: int = 160) -> str:
    s = text if isinstance(text, str) else json.dumps(text, ensure_ascii=False, default=str)
    s = " ".join(s.split())
    return s if len(s) <= n else s[: n - 1] + "…"


class Tracer:
    def __init__(self, run_dir: Path, quiet: bool = False, on_event: Callable[[dict], None] | None = None):
        self.run_dir = run_dir
        self.on_event = on_event  # e.g. the web UI's live stream
        run_dir.mkdir(parents=True, exist_ok=True)
        self.path = run_dir / "trace.jsonl"
        self._f = self.path.open("w", encoding="utf-8")
        self.quiet = quiet
        self.t0 = time.perf_counter()
        self.step = 0
        self.totals = {"llm_calls": 0, "tool_calls": 0, "tool_errors": 0, "prompt_tokens": 0, "completion_tokens": 0, "llm_latency_ms": 0.0}

    def _write(self, kind: str, **data: Any) -> None:
        rec = {"t_ms": round((time.perf_counter() - self.t0) * 1000, 1), "step": self.step, "type": kind, **data}
        self._f.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n")
        self._f.flush()
        if self.on_event is not None:
            try:
                self.on_event(rec)
            except Exception:  # a broken listener must never break a run
                pass

    def say(self, msg: str) -> None:
        if not self.quiet:
            _console.print(msg)

    # -- events -----------------------------------------------------------------------------
    def run_start(self, **meta: Any) -> None:
        self._write("run_start", **meta)
        self.say(f"[bold]▶ {meta.get('engine')} agent[/bold] · case [cyan]{meta.get('case')}[/cyan] · model [magenta]{meta.get('model')}[/magenta]")

    def llm_call(self, latency_ms: float, prompt_tokens: int | None, completion_tokens: int | None, tool_calls: list[dict], content: str, finish_reason: str | None = None) -> None:
        self.step += 1
        self.totals["llm_calls"] += 1
        self.totals["prompt_tokens"] += prompt_tokens or 0
        self.totals["completion_tokens"] += completion_tokens or 0
        self.totals["llm_latency_ms"] += latency_ms
        self._write(
            "llm_call",
            latency_ms=round(latency_ms, 1),
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            finish_reason=finish_reason,
            tool_calls=[{"name": c["name"], "args": c.get("args")} for c in tool_calls],
            content=content,
        )
        calls = ", ".join(f"{c['name']}({_preview(c.get('args') or {}, 60)})" for c in tool_calls) or "final answer"
        self.say(
            f"[dim]step {self.step:>2}[/dim] [bold blue]model[/bold blue] {latency_ms / 1000:5.1f}s "
            f"[dim]{prompt_tokens or 0:>6,}→{completion_tokens or 0:<5,} tok[/dim] → {calls}"
        )

    def tool_call(self, name: str, args: Any, result: str, latency_ms: float, error: str | None) -> None:
        self.totals["tool_calls"] += 1
        if error:
            self.totals["tool_errors"] += 1
        self._write("tool_call", name=name, args=args, latency_ms=round(latency_ms, 1), error=error, result=result)
        colour = "red" if error else "green"
        self.say(f"         [{colour}]tool[/{colour}]  {name} {latency_ms:6.1f}ms → [dim]{_preview(result, 110)}[/dim]")

    def note(self, kind: str, msg: str, **data: Any) -> None:
        self._write(kind, message=msg, **data)
        self.say(f"         [yellow]{kind}[/yellow] {msg}")

    def run_end(self, stop_reason: str, **data: Any) -> dict:
        wall_ms = (time.perf_counter() - self.t0) * 1000
        totals = {**self.totals, "llm_latency_ms": round(self.totals["llm_latency_ms"], 1), "wall_ms": round(wall_ms, 1)}
        self._write("run_end", stop_reason=stop_reason, totals=totals, **data)
        self._f.close()
        self.say(
            f"[bold]■ done[/bold] ({stop_reason}) · {totals['llm_calls']} model calls · {totals['tool_calls']} tool calls "
            f"({totals['tool_errors']} rejected) · {totals['prompt_tokens']:,}+{totals['completion_tokens']:,} tokens · {wall_ms / 1000:.1f}s"
        )
        return totals
