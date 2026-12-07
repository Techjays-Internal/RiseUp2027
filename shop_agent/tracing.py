"""
Step-by-step trace of every run, one JSON object per line (JSONL).

File: traces/run_<timestamp>.jsonl

Event types:
  run_start   run_id, question, model, timestamp
  model_call  step, input_tokens, output_tokens, cost_usd, latency_ms,
              requested ("final" or tool calls)
  tool_call   step, tool, args, result_preview, latency_ms, error
  approval_request  tool, args: the run paused to ask the manager (approval mode)
  approval          item, decision ("approve"/"reject"), note: the manager's answer
  guard       guard (budget, context_trim, schema, loop or untrusted_output), tool, args,
              detail: a harness guard acted (see harness.py)
  run_end     steps, model_calls, tool_calls, tokens, cost_usd, latency_ms, guards,
              final_answer, drafts_created

Cost is an ESTIMATE: tokens times the prices in PRICE_INPUT_PER_MTOK and
PRICE_OUTPUT_PER_MTOK (US dollars per million tokens, set in .env). Through
SubAPI nothing is billed per call, so this is what the run would cost on a
metered API at those prices.

Two classes:
  TraceWriter           plain Python. Writes the file and keeps the totals.
                        The raw loop uses it directly.
  TraceCallbackHandler  LangChain callback handler. LangChain calls its on_*
                        methods around every model call and tool call, and it
                        forwards them to a TraceWriter.
"""

import json
import os
import threading
import time
import uuid
from datetime import datetime
from pathlib import Path

from langchain_core.callbacks import BaseCallbackHandler
from langgraph.errors import GraphBubbleUp

TRACES_DIR = Path(__file__).resolve().parent.parent / "traces"
PREVIEW_CHARS = 300

# Default prices, in US dollars per million tokens. Override them in .env.
DEFAULT_PRICE_INPUT_PER_MTOK = 3.0
DEFAULT_PRICE_OUTPUT_PER_MTOK = 15.0


def _locked(method):
    """Run a TraceWriter method while holding the writer's lock."""
    def wrapper(self, *args, **kwargs):
        with self._lock:
            return method(self, *args, **kwargs)
    return wrapper


class TraceWriter:
    def __init__(self, question: str, model: str, verbose: bool = False, on_event=None):
        TRACES_DIR.mkdir(exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        self.path = TRACES_DIR / f"run_{stamp}.jsonl"
        self.run_id = uuid.uuid4().hex[:12]
        self.verbose = verbose
        self.on_event = on_event  # optional function called with every event (the web UI uses it)
        self.step = 0            # counts model calls and tool calls together
        self.model_calls = 0
        self.tool_calls = 0
        self.input_tokens = 0
        self.output_tokens = 0
        self.cost_usd = 0.0      # estimated; see the note at the top of this file
        self.price_in = float(os.getenv("PRICE_INPUT_PER_MTOK", DEFAULT_PRICE_INPUT_PER_MTOK))
        self.price_out = float(os.getenv("PRICE_OUTPUT_PER_MTOK", DEFAULT_PRICE_OUTPUT_PER_MTOK))
        self.guards = []         # names of the harness guards that acted, in order
        self.drafts = []         # paths of draft files created during the run
        self.tools_used = []     # tool names in call order
        self._started = time.perf_counter()
        self._paused_at = None   # set while the run waits for the manager
        # LangGraph runs parallel tool calls on several threads, so the
        # counters and the file are protected by a lock.
        self._lock = threading.Lock()
        self._write({"type": "run_start", "run_id": self.run_id, "question": question,
                     "model": model, "timestamp": datetime.now().isoformat(timespec="seconds")})
        self._say(f"[run {self.run_id}] {question}")

    # A run that is waiting for the manager is saved to disk (agent.py), so it
    # can be continued after the program restarts. These two methods turn the
    # writer into plain data and back.
    def snapshot(self) -> dict:
        now = self._paused_at or time.perf_counter()
        return {"path": str(self.path), "run_id": self.run_id, "step": self.step,
                "model_calls": self.model_calls, "tool_calls": self.tool_calls,
                "input_tokens": self.input_tokens, "output_tokens": self.output_tokens,
                "cost_usd": self.cost_usd, "guards": self.guards, "drafts": self.drafts,
                "tools_used": self.tools_used, "worked_seconds": now - self._started}

    @classmethod
    def restore(cls, saved: dict, verbose: bool = False, on_event=None) -> "TraceWriter":
        """A writer that carries on an existing trace file (still paused)."""
        writer = cls.__new__(cls)  # skip __init__: no new file, no run_start line
        writer.path = Path(saved["path"])
        writer.run_id = saved["run_id"]
        writer.verbose, writer.on_event = verbose, on_event
        for name in ("step", "model_calls", "tool_calls", "input_tokens", "output_tokens",
                     "cost_usd"):
            setattr(writer, name, saved[name])
        writer.guards, writer.drafts = list(saved["guards"]), list(saved["drafts"])
        writer.tools_used = list(saved["tools_used"])
        writer.price_in = float(os.getenv("PRICE_INPUT_PER_MTOK", DEFAULT_PRICE_INPUT_PER_MTOK))
        writer.price_out = float(os.getenv("PRICE_OUTPUT_PER_MTOK", DEFAULT_PRICE_OUTPUT_PER_MTOK))
        writer._paused_at = time.perf_counter()
        writer._started = writer._paused_at - saved["worked_seconds"]
        writer._lock = threading.Lock()
        return writer

    def _write(self, event: dict) -> None:
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(event, ensure_ascii=False, default=str) + "\n")
        if self.on_event:
            self.on_event(event)

    def _say(self, text: str) -> None:
        if self.verbose:
            print(text, flush=True)

    @_locked
    def model_call(self, input_tokens: int, output_tokens: int, latency_ms: int,
                   tool_calls: list[dict], error: str | None = None) -> None:
        self.step += 1
        self.model_calls += 1
        self.input_tokens += input_tokens
        self.output_tokens += output_tokens
        cost = (input_tokens * self.price_in + output_tokens * self.price_out) / 1_000_000
        self.cost_usd += cost
        requested = tool_calls if tool_calls else "final"
        self._write({"type": "model_call", "step": self.step, "input_tokens": input_tokens,
                     "output_tokens": output_tokens, "cost_usd": round(cost, 6),
                     "latency_ms": latency_ms, "requested": requested, "error": error})
        names = ", ".join(c["tool"] for c in tool_calls) if tool_calls else "final answer"
        self._say(f"  step {self.step:>2}  model  {input_tokens} in / {output_tokens} out  "
                  f"~${cost:.4f}  {latency_ms} ms  -> {error or names}")

    @_locked
    def tool_call(self, tool: str, args: dict, result: str, latency_ms: int,
                  error: str | None = None) -> None:
        self.step += 1
        self.tool_calls += 1
        self.tools_used.append(tool)
        result = result if isinstance(result, str) else json.dumps(result, default=str)
        # Remember draft files so the run summary can list them.
        try:
            parsed = json.loads(result)
            if isinstance(parsed, dict):
                if parsed.get("status") in ("draft_created", "approved", "rejected"):
                    self.drafts.append(parsed["path"])
                error = error or parsed.get("error")
        except (ValueError, TypeError):
            pass
        self._write({"type": "tool_call", "step": self.step, "tool": tool, "args": args,
                     "result_preview": result[:PREVIEW_CHARS], "latency_ms": latency_ms,
                     "error": error})
        self._say(f"  step {self.step:>2}  tool   {tool}({json.dumps(args, default=str)})  "
                  f"{latency_ms} ms\n           -> {result[:150]}")

    @_locked
    def guard(self, guard: str, tool: str | None = None, args: dict | None = None,
              detail: str = "") -> None:
        """A harness guard acted: it refused a tool call, trimmed the context
        or stopped the run. Not a step: nothing was run."""
        self.guards.append(guard)
        self._write({"type": "guard", "step": self.step, "guard": guard, "tool": tool,
                     "args": args, "detail": detail})
        self._say(f"           guard: {guard}" + (f" on {tool}" if tool else "") + f" - {detail}")

    @_locked
    def approval_request(self, tool: str, args: dict) -> None:
        """The run paused inside a draft tool to ask the manager."""
        self._write({"type": "approval_request", "step": self.step, "tool": tool, "args": args})
        self._say(f"           waiting for the manager: {tool}({json.dumps(args, default=str)})")

    @_locked
    def approval(self, item: str, decision: str, note: str = "") -> None:
        """The manager's answer to one request."""
        self._write({"type": "approval", "step": self.step, "item": item,
                     "decision": decision, "note": note})
        self._say(f"           manager: {decision} {item}" + (f" ({note})" if note else ""))

    # The clock stops while the run waits for a person, so "latency" is the
    # time the agent worked, not the time the manager took to decide.
    def pause_clock(self) -> None:
        self._paused_at = time.perf_counter()

    def resume_clock(self) -> None:
        if self._paused_at is not None:
            self._started += time.perf_counter() - self._paused_at
            self._paused_at = None

    def summary(self, status: str, final_answer: str = "") -> dict:
        """The run's totals so far."""
        now = self._paused_at or time.perf_counter()
        return {
            "type": "run_end", "run_id": self.run_id, "status": status,
            "steps": self.step, "model_calls": self.model_calls, "tool_calls": self.tool_calls,
            "input_tokens": self.input_tokens, "output_tokens": self.output_tokens,
            "total_tokens": self.input_tokens + self.output_tokens,
            "cost_usd": round(self.cost_usd, 6), "guards": list(self.guards),
            "latency_ms": int((now - self._started) * 1000),
            "final_answer": final_answer, "drafts_created": self.drafts,
        }

    def run_end(self, final_answer: str, status: str = "ok") -> dict:
        summary = self.summary(status, final_answer)
        self._write(summary)
        return summary


class TraceCallbackHandler(BaseCallbackHandler):
    """Forwards LangChain's model and tool events to a TraceWriter."""

    def __init__(self, writer: TraceWriter):
        self.writer = writer
        self._started = {}  # LangChain run_id -> (start time, tool name, tool args)

    # --- model calls ---
    def on_chat_model_start(self, serialized, messages, *, run_id, **kwargs):
        self._started[run_id] = (time.perf_counter(), None, None)

    def on_llm_end(self, response, *, run_id, **kwargs):
        started, _, _ = self._started.pop(run_id, (time.perf_counter(), None, None))
        message = response.generations[0][0].message
        usage = message.usage_metadata or {}
        calls = [{"tool": c["name"], "args": c["args"]} for c in message.tool_calls]
        self.writer.model_call(usage.get("input_tokens", 0), usage.get("output_tokens", 0),
                               _ms_since(started), calls)

    def on_llm_error(self, error, *, run_id, **kwargs):
        started, _, _ = self._started.pop(run_id, (time.perf_counter(), None, None))
        self.writer.model_call(0, 0, _ms_since(started), [], error=_short(error))

    # --- tool calls ---
    def on_tool_start(self, serialized, input_str, *, run_id, inputs=None, **kwargs):
        name = (serialized or {}).get("name") or kwargs.get("name") or "unknown_tool"
        args = inputs if inputs is not None else {"input": input_str}
        self._started[run_id] = (time.perf_counter(), name, args)

    def on_tool_end(self, output, *, run_id, **kwargs):
        started, name, args = self._started.pop(run_id, (time.perf_counter(), "unknown_tool", {}))
        content = getattr(output, "content", output)  # ToolMessage or a plain value
        self.writer.tool_call(name, args, content, _ms_since(started))

    def on_tool_error(self, error, *, run_id, **kwargs):
        started, name, args = self._started.pop(run_id, (time.perf_counter(), "unknown_tool", {}))
        if isinstance(error, GraphBubbleUp):
            # Not a failure: the tool called interrupt() to ask the manager.
            # LangGraph stops the run by raising this through the tool.
            self.writer.approval_request(name, args)
            return
        self.writer.tool_call(name, args, "", _ms_since(started), error=_short(error))


def _ms_since(started: float) -> int:
    return int((time.perf_counter() - started) * 1000)


def _short(error: BaseException) -> str:
    return f"{type(error).__name__}: {error}"[:PREVIEW_CHARS]
