"""
app.py: InsightPilot built with the Pydantic AI framework (Week 1, Thursday).

SAME AGENT, LESS PLUMBING
    raw_loop.py wrote the loop by hand. Here Pydantic AI runs it for us:
        agent.run_sync(question)  ==  "ask Claude -> run tools -> feed back -> repeat"
    What the framework now handles (see DECISIONS.md #7 for the tedious list):
      - converting replies to messages, matching tool_call_ids
      - parsing tool arguments AND validating them against our type hints
        (bad arguments are sent back to Claude to retry, instead of crashing)
      - the step limit (UsageLimits) and token totals

WHAT WE STILL OWN
    - the tools (tools.py) and the instructions (SYSTEM_PROMPT)
    - the trace: we turn the framework's message history into the same JSONL
      format as raw_loop.py, so both agents can be compared and evaluated.

RUN (subAPI running in WSL)
    python agent/app.py "What was net revenue by region last quarter?"
"""

from __future__ import annotations

import json
import os
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")   # hide the framework's startup banner

from dotenv import load_dotenv
from pydantic_ai import Agent, RunContext, Tool, UsageLimits, capture_run_messages
from pydantic_ai.exceptions import UsageLimitExceeded
from pydantic_ai.messages import ModelResponse, RetryPromptPart, TextPart, ToolCallPart, ToolReturnPart
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.openai import OpenAIProvider

import tools as T
from raw_loop import MAX_STEPS, MAX_TOOL_RESULT_CHARS, SYSTEM_PROMPT
from trace import Trace

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")
DEFAULT_MODEL = os.getenv("LLM_MODEL", "claude")


def make_model(name: str | None = None) -> OpenAIChatModel:
    """The model is one object, so swapping models (Week 3) is a one-line change."""
    return OpenAIChatModel(name or DEFAULT_MODEL, provider=OpenAIProvider(
        base_url=os.getenv("LLM_BASE_URL", "http://127.0.0.1:8787/v1"),
        api_key=os.getenv("LLM_API_KEY", "local-dev")))


# ---------------------------------------------------------------------------
# Tools. Thin wrappers around tools.py that also time each call.
# `ctx` is filled in by the framework; Claude only sees the other arguments.
# ---------------------------------------------------------------------------
@dataclass
class Deps:
    """Per-run data the tools can reach: here, how long each tool call took."""
    tool_latency: dict[str, float] = field(default_factory=dict)


def _run(ctx: RunContext[Deps], fn, **kwargs):
    t0 = time.perf_counter()
    result = fn(**kwargs)
    ctx.deps.tool_latency[ctx.tool_call_id] = round(time.perf_counter() - t0, 3)
    text = json.dumps(result, default=str)
    if len(text) > MAX_TOOL_RESULT_CHARS:              # keep huge results out of the conversation
        return text[:MAX_TOOL_RESULT_CHARS] + "... [truncated]"
    return result


def list_tables(ctx: RunContext[Deps]) -> dict:
    return _run(ctx, T.list_tables)


def describe_table(ctx: RunContext[Deps], table: str) -> dict:
    return _run(ctx, T.describe_table, table=table)


def get_metric_definitions(ctx: RunContext[Deps], metric: str | None = None) -> dict:
    return _run(ctx, T.get_metric_definitions, metric=metric)


def run_sql(ctx: RunContext[Deps], sql: str) -> dict:
    return _run(ctx, T.run_sql, sql=sql)


_DESC = {s["name"]: s["description"] for s in T.TOOL_SCHEMAS}   # same descriptions as raw loop
TOOLS = [Tool(fn, description=_DESC[fn.__name__], strict=False)  # strict=False: subAPI limitation
         for fn in (list_tables, describe_table, get_metric_definitions, run_sql)]


def build_agent(model_name: str | None = None) -> Agent:
    return Agent(make_model(model_name), deps_type=Deps, instructions=SYSTEM_PROMPT,
                 tools=TOOLS, retries=2)


# ---------------------------------------------------------------------------
# Trace: replay the framework's message history into our JSONL format
# ---------------------------------------------------------------------------
def _write_trace(trace: Trace, messages, deps: Deps) -> None:
    step, args_by_id = 0, {}
    for m in messages:
        if isinstance(m, ModelResponse):
            step += 1
            calls = [p for p in m.parts if isinstance(p, ToolCallPart)]
            for c in calls:
                args_by_id[c.tool_call_id] = c.args_as_dict()
            u = m.usage
            secs = m.duration.total_seconds() if hasattr(m.duration, "total_seconds") else m.duration
            trace.log("model_call", step=step, latency_s=round(secs, 2) if secs is not None else None,
                      finish_reason=m.finish_reason,
                      usage={"prompt_tokens": u.input_tokens, "completion_tokens": u.output_tokens,
                             "total_tokens": u.input_tokens + u.output_tokens},
                      content="".join(p.content for p in m.parts if isinstance(p, TextPart)),
                      tool_calls=[{"name": c.tool_name, "arguments": c.args_as_dict()} for c in calls])
            continue
        for p in m.parts:                                   # a request: tool results / retries
            if isinstance(p, ToolReturnPart):
                content = p.content
                trace.log("tool_call", step=step, tool=p.tool_name,
                          arguments=args_by_id.get(p.tool_call_id, {}),
                          latency_s=deps.tool_latency.get(p.tool_call_id),
                          error=content.get("error") if isinstance(content, dict) else None,
                          result_preview=json.dumps(content, default=str)[:500])
            elif isinstance(p, RetryPromptPart):            # framework rejected bad arguments
                trace.log("tool_retry", step=step, tool=p.tool_name,
                          detail=str(p.content)[:500])


def run_agent(question: str, model_name: str | None = None, verbose: bool = True) -> dict:
    """Answer one question. Returns the same summary dict as raw_loop.run_agent."""
    agent = build_agent(model_name)
    trace = Trace(question, model=model_name or DEFAULT_MODEL)
    deps = Deps()
    status, answer = "ok", ""
    with capture_run_messages() as messages:          # keeps the history even if the run fails
        try:
            result = agent.run_sync(question, deps=deps,
                                    usage_limits=UsageLimits(request_limit=MAX_STEPS))
            answer = result.output
        except UsageLimitExceeded:
            status, answer = "max_steps", f"Stopped after {MAX_STEPS} steps without a final answer."
        except Exception as e:                         # subAPI down, timeout, usage limit…
            status, answer = "model_error", f"Model call failed: {e}"
    _write_trace(trace, messages, deps)
    if verbose:
        for line in open(trace.path, encoding="utf-8"):
            ev = json.loads(line)
            if ev["event"] == "tool_call":
                shown = ev["arguments"].get("sql", ev["arguments"]) if ev["tool"] == "run_sql" else ev["arguments"]
                print(f"[step {ev['step']}] {ev['tool']}({str(shown)[:150]})"
                      f" -> {'ERROR: ' + ev['error'][:100] if ev['error'] else 'ok'}")
            elif ev["event"] == "tool_retry":
                print(f"[step {ev['step']}] {ev['tool']} -> arguments rejected, Claude asked to retry")
    return trace.finish(answer, status=status)


if __name__ == "__main__":
    q = " ".join(sys.argv[1:]) or "What was net revenue by region last quarter?"
    print(f"Question: {q}")
    r = run_agent(q)
    print("\n" + r["answer"])
    print(f"\n--- {r['status']} | {r['model_calls']} model calls, {r['tool_calls']} tool calls | "
          f"{r['total_tokens']} tokens | {r['total_latency_s']}s\n--- trace: {r['trace_file']}")
