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
from dataclasses import dataclass, field, replace
from pathlib import Path

os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")   # hide the framework's startup banner

from dotenv import load_dotenv
from openai import AsyncOpenAI
from pydantic_ai import Agent, RunContext, Tool, UsageLimits, capture_run_messages
from pydantic_ai.capabilities import ProcessHistory
from pydantic_ai.exceptions import UsageLimitExceeded
from pydantic_ai.messages import (ModelMessage, ModelRequest, ModelResponse, RetryPromptPart, TextPart,
                                  ToolCallPart, ToolReturnPart)
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.openai import OpenAIProvider

import tools as T
from llm import API_KEY, BASE_URL, MODEL_MAX_RETRIES, MODEL_TIMEOUT_S
from pricing import cost_usd
from raw_loop import MAX_COST_USD, MAX_STEPS, MAX_TOOL_RESULT_CHARS, SYSTEM_PROMPT, cost_cap_message
from trace import Trace

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")
DEFAULT_MODEL = os.getenv("LLM_MODEL", "claude")


def make_model(name: str | None = None) -> OpenAIChatModel:
    """The model is one object, so swapping models (Week 3) is a one-line change.
    Week 2: same timeout and retry-with-backoff policy as llm.py (see the comment there)."""
    client = AsyncOpenAI(base_url=BASE_URL, api_key=API_KEY,
                         timeout=MODEL_TIMEOUT_S, max_retries=MODEL_MAX_RETRIES)
    return OpenAIChatModel(name or DEFAULT_MODEL, provider=OpenAIProvider(openai_client=client))


# ---------------------------------------------------------------------------
# Tools. Thin wrappers around tools.py that also time each call.
# `ctx` is filled in by the framework; Claude only sees the other arguments.
# ---------------------------------------------------------------------------
@dataclass
class Deps:
    """Per-run data the tools can reach."""
    tool_latency: dict[str, float] = field(default_factory=dict)    # how long each tool call took
    full_results: dict[str, object] = field(default_factory=dict)   # untrimmed results, for the trace
    guard: T.LoopGuard = field(default_factory=T.LoopGuard)         # Week 2: loop detection
    model_name: str = ""                                            # for the cost cap's price lookup


def _run(ctx: RunContext[Deps], name: str, **kwargs):
    """Week 2: every tool goes through tools.call_tool, the same path as the hand-written loop,
    so both agents get input validation, crash protection, malformed-data checks, fault injection
    and loop detection."""
    t0 = time.perf_counter()
    result = T.call_tool_guarded(name, {k: v for k, v in kwargs.items() if v is not None}, ctx.deps.guard)
    ctx.deps.tool_latency[ctx.tool_call_id] = round(time.perf_counter() - t0, 3)
    ctx.deps.full_results[ctx.tool_call_id] = result
    text = json.dumps(result, default=str)
    if len(text) > MAX_TOOL_RESULT_CHARS:              # keep huge results out of the conversation
        return text[:MAX_TOOL_RESULT_CHARS] + "... [truncated]"
    return result


# The "Args:" sections below are read by Pydantic AI and sent to Claude as the description of each
# argument (Week 1 grader: "add per-argument descriptions to the tool schemas").
def list_tables(ctx: RunContext[Deps]) -> dict:
    """List every source table."""
    return _run(ctx, "list_tables")


def describe_table(ctx: RunContext[Deps], table: str) -> dict:
    """Describe one table.

    Args:
        table: Exact table name from list_tables, e.g. 'orders' or 'order_items'.
    """
    return _run(ctx, "describe_table", table=table)


def get_metric_definitions(ctx: RunContext[Deps], metric: str | None = None) -> dict:
    """Get a business metric definition.

    Args:
        metric: Metric name or business synonym, e.g. 'net_revenue', 'sales', 'aov',
            'gross_margin_pct'. Leave empty to get every metric, synonym and rule at once.
    """
    return _run(ctx, "get_metric_definitions", metric=metric)


def run_sql(ctx: RunContext[Deps], sql: str) -> dict:
    """Run one read-only query.

    Args:
        sql: One DuckDB SELECT or WITH query, no semicolons in the middle. Aggregate in SQL;
            at most 200 rows come back.
    """
    return _run(ctx, "run_sql", sql=sql)


_DESC = {s["name"]: s["description"] for s in T.TOOL_SCHEMAS}   # same descriptions as raw loop
TOOLS = [Tool(fn, description=_DESC[fn.__name__], strict=False)  # strict=False: subAPI limitation
         for fn in (list_tables, describe_table, get_metric_definitions, run_sql)]


# ---------------------------------------------------------------------------
# Context management (Week 2, Wednesday, DECISIONS #14)
#   Every step resends the WHOLE conversation to Claude. A 4k-token describe_table result from
#   step 1 is paid for again at step 2, 3, 4... This "history processor" runs before each Claude
#   call and replaces OLD, BIG lookup results with a one-line stub.
#   What is kept:
#     - every run_sql result: those hold the numbers the final answer quotes
#     - every error: small, and Claude needs them to avoid repeating a mistake
#     - the newest tool results: Claude hasn't read them yet
#   The trimmed lookups (table/column/metric info) are in the DATA SUMMARY anyway.
# ---------------------------------------------------------------------------
TRIM_OVER_CHARS = 500         # results smaller than this aren't worth trimming
                              # (a describe_table result is ~1,000 chars, the full glossary ~4,200)
KEEP_TOOLS = {"run_sql"}


def trim_old_tool_results(messages: list[ModelMessage]) -> list[ModelMessage]:
    last_request = max((i for i, m in enumerate(messages) if isinstance(m, ModelRequest)), default=-1)
    out = []
    for i, m in enumerate(messages):
        if isinstance(m, ModelRequest) and i != last_request:
            parts = []
            for p in m.parts:
                if isinstance(p, ToolReturnPart) and p.tool_name not in KEEP_TOOLS:
                    text = p.model_response_str()
                    if len(text) > TRIM_OVER_CHARS and '"error"' not in text[:20]:
                        p = replace(p, content=f"[{p.tool_name} result already read; removed to save "
                                               f"space ({len(text):,} chars). Call again if needed.]")
                parts.append(p)
            m = replace(m, parts=parts)
        out.append(m)
    return out


# ---------------------------------------------------------------------------
# Cost cap (Week 2, Thursday, DECISIONS #15). Same rule as raw_loop.py: before each Claude call,
# if this question has already spent MAX_COST_USD (estimated), stop cleanly instead of calling again.
# ---------------------------------------------------------------------------
class CostLimitReached(Exception):
    def __init__(self, spent: float):
        super().__init__(f"cost limit reached: ${spent:.4f}")
        self.spent = spent


def check_cost(ctx: RunContext[Deps], messages: list[ModelMessage]) -> list[ModelMessage]:
    spent = cost_usd(ctx.deps.model_name, ctx.usage.input_tokens, ctx.usage.output_tokens)
    if spent >= MAX_COST_USD:
        raise CostLimitReached(spent)
    return messages


def build_agent(model_name: str | None = None) -> Agent:
    return Agent(make_model(model_name), deps_type=Deps, instructions=SYSTEM_PROMPT,
                 tools=TOOLS, retries=2,
                 capabilities=[ProcessHistory(check_cost), ProcessHistory(trim_old_tool_results)])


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
                content = deps.full_results.get(p.tool_call_id, p.content)   # untrimmed version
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
    deps = Deps(model_name=model_name or DEFAULT_MODEL)
    status, answer = "ok", ""
    with capture_run_messages() as messages:          # keeps the history even if the run fails
        try:
            result = agent.run_sync(question, deps=deps,
                                    usage_limits=UsageLimits(request_limit=MAX_STEPS))
            answer = result.output
        except UsageLimitExceeded:
            status, answer = "max_steps", f"Stopped after {MAX_STEPS} steps without a final answer."
        except CostLimitReached as e:
            status, answer = "cost_cap", cost_cap_message(e.spent)
        except Exception as e:                         # subAPI down, timeout, usage limit…
            status, answer = "model_error", f"Model call failed: {e}"
    _write_trace(trace, messages, deps)
    if status == "cost_cap":
        trace.log("cost_cap", spent_usd=round(trace.cost, 6), limit_usd=MAX_COST_USD)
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
          f"{r['total_tokens']} tokens | ~${r['total_cost_usd']:.4f} | {r['total_latency_s']}s"
          f"\n--- trace: {r['trace_file']}")
