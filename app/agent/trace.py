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

# USD per 1M tokens (input, output, cache read). Local models cost nothing.
# Cache writes (5-minute TTL) cost 1.25x the input price.
PRICES = {
    "claude-opus-5-5": (4.00, 20.00, 0.20),
    "claude-sonnet-5-5": (2.00, 10.00, 0.20),
    "claude-haiku-5-5": (0.10, 0.50, 0.01),
}
CACHE_WRITE_MULTIPLIER = 1.25


def step_cost(model: str, tin: int, tout: int, cache_read: int = 0, cache_write: int = 0) -> float:
    """`tin` is the TOTAL prompt size (LangChain adds the cached parts back in)."""
    pin, pout, pread = PRICES.get(model, (0, 0, 0))
    fresh = max(tin - cache_read - cache_write, 0)
    usd = fresh * pin + cache_read * pread + cache_write * pin * CACHE_WRITE_MULTIPLIER + tout * pout
    return round(usd / 1_000_000, 6)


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
        details = usage.get("input_token_details") or {}
        cread = details.get("cache_read") or 0
        cwrite = (details.get("cache_creation") or 0) + (details.get("ephemeral_5m_input_tokens") or 0) \
            + (details.get("ephemeral_1h_input_tokens") or 0)
        meta = (getattr(msg, "response_metadata", None) or {}) if msg else {}
        cleared = [e for e in (meta.get("context_management") or {}).get("applied_edits") or []]
        self.data["steps"].append({
            "type": "model_call", "latency_ms": ms, "input_tokens": tin, "output_tokens": tout,
            "cache_read_tokens": cread, "cache_write_tokens": cwrite,
            "cost_usd": step_cost(self.model, tin, tout, cread, cwrite),
            **({"context_cleared": cleared} if cleared else {}),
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

    # ---- harness guards (custom events from graph.py) ----
    def on_custom_event(self, name, data, *, run_id, **kw):
        if name == "loop_blocked":
            self.data["steps"].append({"type": "guard", "name": "loop_detected", "error": True,
                                       "detail": f"{data['name']}({_short(data['args'], 120)}) "
                                                 f"refused: already called {data['times']} times"})
        elif name == "one_at_a_time":
            self.data["steps"].append({"type": "guard", "name": "one_at_a_time", "error": False,
                                       "detail": f"kept {data['kept']}, dropped {', '.join(data['dropped'])} "
                                                 "(the model asks again for them next step)"})
        elif name == "ungrounded_args":
            self.data["steps"].append({"type": "guard", "name": "ungrounded_args", "error": True,
                                       "detail": f"{data['name']} refused: {data['fields']} not given by the user"})
        elif name == "output_blocked":
            self.data["steps"].append({"type": "guard", "name": "output_blocked", "error": True,
                                       "detail": f"{data['where']} withheld: mentioned out-of-scope employees "
                                                 f"{', '.join(data['employees'])}"})
        elif name == "budget_stop":
            self.data["steps"].append({"type": "guard", "name": "budget_stop", "error": True,
                                       "detail": f"{data['reason']} reached after {data['calls']} model calls, "
                                                 f"${data['usd']:.4f}: stopped without another model call"})

    # ---- finish ----
    def finish(self, outcome: str) -> dict:
        model_steps = [s for s in self.data["steps"] if s["type"] == "model_call"]
        self.data["outcome"] = outcome
        self.data["totals"] = {
            "latency_ms": round((time.perf_counter() - self._t0) * 1000),
            "model_calls": len(model_steps),
            "tool_calls": sum(s["type"] == "tool_call" for s in self.data["steps"]),
            "tool_errors": sum(s["type"] == "tool_call" and bool(s.get("error")) for s in self.data["steps"]),
            "input_tokens": sum(s["input_tokens"] for s in model_steps),
            "output_tokens": sum(s["output_tokens"] for s in model_steps),
            "cache_read_tokens": sum(s.get("cache_read_tokens", 0) for s in model_steps),
            "guards": sum(s["type"] == "guard" for s in self.data["steps"]),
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
            cache = f" cached={s['cache_read_tokens']}" if s.get("cache_read_tokens") else ""
            cleared = "  [old tool results cleared]" if s.get("context_cleared") else ""
            lines.append(f"  {i:>2}. MODEL  {s['latency_ms']:>6} ms  in={s['input_tokens']}{cache} out={s['output_tokens']}"
                         f"  ${s['cost_usd']:.4f}  -> {calls}{cleared}")
        elif s["type"] == "tool_call":
            flag = "ERR " if s["error"] else ""
            lines.append(f"  {i:>2}. TOOL   {s['latency_ms']:>6} ms  {flag}{s['name']}({_short(s['args'], 120)})"
                         f"  => {_short(s['result'], 160)}")
        elif s["type"] == "guard":
            lines.append(f"  {i:>2}. GUARD  {s['name']}: {s['detail']}")
        else:
            lines.append(f"  {i:>2}. {s['type'].upper()}  {s.get('error', '')}")
    T = t["totals"]
    lines.append(f"TOTAL  {T['latency_ms']} ms · {T['model_calls']} model calls · {T['tool_calls']} tool calls "
                 f"({T.get('tool_errors', 0)} errors) · {T['input_tokens']}+{T['output_tokens']} tokens · ${T['cost_usd']:.4f} · outcome={t['outcome']}")
    return "\n".join(lines)
