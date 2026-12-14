"""Step-by-step run trace: one JSON line per event in runs/<run_id>.jsonl.

Each model call records the model that served it, tokens, latency, stop reason and the
tool calls it asked for; each tool call records its input, latency and a short result.
With echo on, a readable line per step goes to stderr for the live demo.
"""

from __future__ import annotations

import dataclasses
import datetime as dt
import json
import sys
import time
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING

from agent import pricing, usage
from agent.guards import read_limits

if TYPE_CHECKING:
    from agent.llm import ModelTurn

# The cost basis of a run that made no model call.
NO_CALLS_BASIS = "no model calls"
RUNS_DIR = Path(__file__).resolve().parent.parent / "runs"


def elapsed_ms(start: float) -> float:
    """Milliseconds since `start`, rounded to 0.1 ms.

    Args:
        start: A `time.perf_counter()` reading.

    Returns:
        The time passed since `start` in milliseconds, rounded to 1 decimal.
    """
    return round((time.perf_counter() - start) * 1000, 1)


def _short(value: object, limit: int = 160) -> str:
    """The value as JSON, cut to `limit` characters with "..." when longer."""
    text = json.dumps(value, default=str)
    return text if len(text) <= limit else text[: limit - 3] + "..."


class Tracer:
    """Records one run's events and running totals, and writes them as JSON lines.

    The run limits are read from env once, here, kept as `limits` for
    every check in the run, and recorded on run_start.

    Args:
        engine: "raw" or "graph".
        model: Name of the model driving the run.
        as_of: The asking day.
        echo: Print a readable line per event to stderr.
        runs_dir: Folder for the trace file; None keeps the events in memory only.
        on_event: Called with each event as it is recorded, so a caller can show progress
            while the run is still going; None calls nothing.
    """

    def __init__(
        self,
        engine: str,
        model: str,
        as_of: dt.date,
        echo: bool = False,
        runs_dir: Path | None = RUNS_DIR,
        on_event: Callable[[dict], None] | None = None,
    ) -> None:
        self.run_id = dt.datetime.now().strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6]
        self.engine, self.model, self.echo = engine, model, echo
        self.on_event = on_event
        self.start = time.perf_counter()
        self.limits = read_limits()
        self.events: list[dict] = []
        self.llm_calls: list[dict] = []  # one usage record per model call
        self.totals = {
            "model_calls": 0,
            "tool_calls": 0,
            "input_tokens": 0,
            "output_tokens": 0,
            "cost_usd": 0.0,
            "est_cost_usd": 0.0,
            "cost_basis": NO_CALLS_BASIS,
            "max_context_chars": 0,
            "model_ms": 0.0,
            "tool_ms": 0.0,
        }
        self.path: Path | None = None
        if runs_dir is not None:
            runs_dir.mkdir(parents=True, exist_ok=True)
            self.path = runs_dir / f"{self.run_id}.jsonl"
        limits = dataclasses.asdict(self.limits)
        self.emit("run_start", engine=engine, model=model, as_of=as_of.isoformat(), limits=limits)

    def emit(self, event: str, **data: object) -> None:
        """Record one event, append it to the trace file and echo it if asked.

        Args:
            event: Event name, such as "question", "repair" or "guardrail".
            **data: Event fields; values that are not JSON are written with str().
        """
        record = {
            "run_id": self.run_id,
            "t_ms": elapsed_ms(self.start),
            "event": event,
            **data,
        }
        self.events.append(record)
        if self.path:
            with self.path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(record, default=str) + "\n")
        if self.echo:
            print(self._line(record), file=sys.stderr, flush=True)
        if self.on_event:
            self.on_event(record)

    def model_call(
        self,
        turn: int,
        mt: ModelTurn,
        context_chars: int,
        trimmed_chars: int = 0,
        request: tuple | None = None,
    ) -> None:
        """Record a model call and add its tokens, cost and latency to the totals.

        Args:
            turn: The model turn number, from 1.
            mt: The model's reply.
            context_chars: Characters sent: the system prompt plus
                the conversation as JSON.
            trimmed_chars: Characters cut from older similar-day rows
                to keep the copy sent under the context cap.
            request: (system, messages sent, tools, model name); when given, a usage
                record for the LlmCall table is kept in `llm_calls`.
        """
        est, basis = pricing.estimate(mt.model, mt.input_tokens, mt.output_tokens)
        cum = self.totals["est_cost_usd"]
        # An unpriced call makes the run total unknown, with its reason.
        if cum is not None:
            cum = None if est is None else round(cum + est, 6)
            self.totals["est_cost_usd"], self.totals["cost_basis"] = cum, basis
        self.totals["max_context_chars"] = max(self.totals["max_context_chars"], context_chars)
        self.totals["model_calls"] += 1
        self.totals["input_tokens"] += mt.input_tokens
        self.totals["output_tokens"] += mt.output_tokens
        self.totals["cost_usd"] = round(self.totals["cost_usd"] + mt.cost_usd, 6)
        self.totals["model_ms"] += mt.latency_ms
        if request is not None:
            self.llm_calls.append(usage.collect(self.run_id, mt, est, basis, request))
        self.emit(
            "model_call",
            turn=turn,
            model=mt.model,
            latency_ms=mt.latency_ms,
            input_tokens=mt.input_tokens,
            output_tokens=mt.output_tokens,
            cost_usd=mt.cost_usd,
            est_cost_usd=est,
            cost_basis=basis,
            cum_est_cost_usd=cum,
            context_chars=context_chars,
            trimmed_chars=trimmed_chars,
            stop_reason=mt.stop_reason,
            tool_calls=[{"name": c["name"], "input": c["input"]} for c in mt.tool_calls],
            thinking_blocks=sum(1 for b in mt.blocks if b["type"] == "thinking"),
            **mt.extra,
        )

    def tool_call(
        self,
        name: str,
        args: dict,
        result: dict,
        is_error: bool,
        latency_ms: float,
        ran: bool = True,
    ) -> None:
        """Record a tool call and add its latency to the totals.

        Args:
            name: Tool name.
            args: The call's arguments.
            result: What the tool returned; on failure an {"error": ...}
                dict, with a "kind" when the tool names one.
            is_error: Whether the call failed.
            latency_ms: How long the call took in milliseconds.
            ran: False when the tool was not run, as for a repeat.
        """
        self.totals["tool_calls"] += 1
        self.totals["tool_ms"] += latency_ms
        self.emit(
            "tool_call",
            name=name,
            input=args,
            is_error=is_error,
            kind=result.get("kind", "error") if is_error else "ok",
            ran=ran,
            latency_ms=latency_ms,
            result=result,
            result_chars=len(json.dumps(result, default=str)),
        )

    def finish(
        self,
        answer: dict,
        guardrail_notes: list[str],
        error: str | None = None,
        ended_by: str | None = None,
    ) -> dict:
        """Record the end of the run and return the final totals.

        Args:
            answer: The final answer.
            guardrail_notes: What the guardrails changed.
            error: Why the run stopped early, or None.
            ended_by: How the run ended, such as "answer" or "turn_cap".

        Returns:
            The totals, with wall time added and timings rounded to 0.1 ms.
        """
        totals = {**self.totals, "wall_ms": elapsed_ms(self.start)}
        totals["model_ms"] = round(totals["model_ms"], 1)
        totals["tool_ms"] = round(totals["tool_ms"], 1)
        self.emit(
            "run_end",
            answer=answer,
            guardrail_notes=guardrail_notes,
            error=error,
            ended_by=ended_by,
            totals=totals,
        )
        return totals

    @staticmethod
    def _line(r: dict) -> str:
        """One readable line for an event, for the live trace on stderr."""
        t = f"[{r['t_ms']:>8.1f} ms]"
        e = r["event"]
        if e == "run_start":
            return f"{t} RUN   engine={r['engine']} model={r['model']} as_of={r['as_of']}"
        if e == "model_call":
            calls = ", ".join(c["name"] for c in r["tool_calls"]) or "-"
            return (
                f"{t} MODEL turn {r['turn']} {r['model']} {r['latency_ms']} ms "
                f"in={r['input_tokens']} out={r['output_tokens']} stop={r['stop_reason']} "
                f"tools=[{calls}]"
            )
        if e == "tool_call":
            flag = " ERROR" if r["is_error"] else ""
            return (
                f"{t} TOOL  {r['name']}({_short(r['input'], 80)}) {r['latency_ms']} ms{flag} "
                f"-> {_short(r['result'])}"
            )
        if e == "repair":
            return f"{t} REPAIR {r['problem']}"
        if e == "guardrail":
            return f"{t} GUARD {r['note']}"
        if e == "run_end":
            tot = r["totals"]
            est = "n/a" if tot["est_cost_usd"] is None else f"${tot['est_cost_usd']:.3f}"
            return (
                f"{t} END   status={r['answer'].get('status')} ended_by={r['ended_by']} "
                f"model_calls={tot['model_calls']} tool_calls={tot['tool_calls']} "
                f"tokens in={tot['input_tokens']} out={tot['output_tokens']} "
                f"est={est} ({tot['cost_basis']}) billed=${tot['cost_usd']:.4f} "
                f"model={tot['model_ms']} ms tools={tot['tool_ms']} ms wall={tot['wall_ms']} ms"
            )
        rest = {k: v for k, v in r.items() if k not in ("run_id", "t_ms", "event")}
        return f"{t} {e.upper()} {_short(rest)}"
