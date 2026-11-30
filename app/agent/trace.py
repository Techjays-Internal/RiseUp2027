"""Step-by-step trace of every agent run: model calls (tokens, latency, cost),
tool calls (arguments, result, latency) and totals. Saved as JSON in traces/.

How it works: LangChain calls our TraceRecorder at the start/end of every model
call and tool call (a "callback"). We just write down what happened and when.
"""
import json
import time
import uuid
from datetime import datetime
from pathlib import Path

from langchain_core.callbacks import BaseCallbackHandler
from langgraph.errors import GraphInterrupt

from app.config import ROOT_DIR as ROOT, get_settings

TRACE_DIR = ROOT / "traces"

# USD per 1M tokens (input, output). Local models cost nothing.
PRICES = {
    "claude-opus-5-5": (4.00, 20.00),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-haiku-5-5": (0.10, 0.50),
}


def _short(value, limit=600) -> str:
    text = value if isinstance(value, str) else json.dumps(value, default=str, ensure_ascii=False)
    return text if len(text) <= limit else text[:limit] + f"... [{len(text) - limit} more chars]"


class TraceRecorder(BaseCallbackHandler):
    def __init__(self, user: str, user_input: str, model: str | None = None):
        s = get_settings()
        self.model = model or s.llm_model
        self.provider = s.llm_provider
        self.data = {"run_id": uuid.uuid4().hex[:12], "started_at": datetime.now().isoformat(timespec="seconds"),
                     "user": user, "provider": self.provider, "model": self.model,
                     "input": user_input, "steps": [], "outcome": None, "totals": {}}
        self._t0 = time.perf_counter()
        self._open: dict = {}

    # ---- model calls ----
    def on_chat_model_start(self, serialized, messages, *, run_id, **kw):
        self._open[run_id] = time.perf_counter()

    def on_llm_end(self, response, *, run_id, **kw):
        ms = round((time.perf_counter() - self._open.pop(run_id, time.perf_counter())) * 1000)
        msg = getattr(response.generations[0][0], "message", None)
        usage = (getattr(msg, "usage_metadata", None) or {}) if msg else {}
        tin, tout = usage.get("input_tokens", 0), usage.get("output_tokens", 0)
        pin, pout = PRICES.get(self.model, (0, 0))
        self.data["steps"].append({
            "type": "model_call", "latency_ms": ms, "input_tokens": tin, "output_tokens": tout,
            "cost_usd": round((tin * pin + tout * pout) / 1_000_000, 6),
            "tool_calls": [{"name": tc["name"], "args": tc["args"]} for tc in getattr(msg, "tool_calls", []) or []],
            "text": _short(msg.text) if msg is not None and msg.text else "",
        })

    def on_llm_error(self, error, *, run_id, **kw):
        self._open.pop(run_id, None)
        self.data["steps"].append({"type": "model_error", "error": _short(str(error))})

    # ---- tool calls ----
    def on_tool_start(self, serialized, input_str, *, run_id, inputs=None, **kw):
        self._open[run_id] = (time.perf_counter(), (serialized or {}).get("name") or kw.get("name"), inputs or input_str)

    def on_tool_end(self, output, *, run_id, **kw):
        t, name, args = self._open.pop(run_id, (time.perf_counter(), "?", None))
        content = getattr(output, "content", output)
        self.data["steps"].append({"type": "tool_call", "name": name, "args": args,
                                   "latency_ms": round((time.perf_counter() - t) * 1000),
                                   "result": _short(content), "error": str(content).startswith("ERROR")})

    def on_tool_error(self, error, *, run_id, **kw):
        t, name, args = self._open.pop(run_id, (time.perf_counter(), "?", None))
        paused = isinstance(error, GraphInterrupt)
        self.data["steps"].append({"type": "tool_call", "name": name, "args": args,
                                   "latency_ms": round((time.perf_counter() - t) * 1000),
                                   "result": "PAUSED: waiting for user confirmation" if paused else _short(str(error)),
                                   "error": not paused})

    # ---- finish ----
    def finish(self, outcome: str) -> dict:
        model_steps = [s for s in self.data["steps"] if s["type"] == "model_call"]
        self.data["outcome"] = outcome
        self.data["totals"] = {
            "latency_ms": round((time.perf_counter() - self._t0) * 1000),
            "model_calls": len(model_steps),
            "tool_calls": sum(s["type"] == "tool_call" for s in self.data["steps"]),
            "input_tokens": sum(s["input_tokens"] for s in model_steps),
            "output_tokens": sum(s["output_tokens"] for s in model_steps),
            "cost_usd": round(sum(s["cost_usd"] for s in model_steps), 6),
        }
        return self.data

    def save(self) -> Path:
        TRACE_DIR.mkdir(exist_ok=True)
        path = TRACE_DIR / f"{datetime.now():%Y%m%d-%H%M%S}-{self.data['run_id']}.json"
        path.write_text(json.dumps(self.data, indent=2, default=str, ensure_ascii=False), encoding="utf-8")
        return path


def traced_invoke(agent, payload, config: dict, user: str, user_input: str, save: bool = True):
    """Run the agent once (a new message or a resume) and record a trace.
    Returns (graph output, trace dict)."""
    rec = TraceRecorder(user, user_input)
    cfg = {**config, "callbacks": [*config.get("callbacks", []), rec]}
    try:
        out = agent.invoke(payload, cfg)
    except Exception as e:
        rec.finish(f"error: {e}")
        if save:
            rec.save()
        raise
    rec.finish("paused_for_confirmation" if out.get("__interrupt__") else "answered")
    if save:
        path = rec.save()
        rec.data["file"] = str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else str(path)
    return out, rec.data


def format_trace(t: dict) -> str:
    """Readable text version for the terminal."""
    lines = [f"TRACE {t['run_id']}  user={t['user']}  model={t['provider']}/{t['model']}",
             f"input: {t['input']}"]
    for i, s in enumerate(t["steps"], 1):
        if s["type"] == "model_call":
            calls = ", ".join(c["name"] for c in s["tool_calls"]) or "final answer"
            lines.append(f"  {i:>2}. MODEL  {s['latency_ms']:>6} ms  in={s['input_tokens']} out={s['output_tokens']}"
                         f"  ${s['cost_usd']:.4f}  -> {calls}")
        elif s["type"] == "tool_call":
            flag = "ERR " if s["error"] else ""
            lines.append(f"  {i:>2}. TOOL   {s['latency_ms']:>6} ms  {flag}{s['name']}({_short(s['args'], 120)})"
                         f"  => {_short(s['result'], 160)}")
        else:
            lines.append(f"  {i:>2}. {s['type'].upper()}  {s.get('error', '')}")
    T = t["totals"]
    lines.append(f"TOTAL  {T['latency_ms']} ms · {T['model_calls']} model calls · {T['tool_calls']} tool calls · "
                 f"{T['input_tokens']}+{T['output_tokens']} tokens · ${T['cost_usd']:.4f} · outcome={t['outcome']}")
    return "\n".join(lines)
