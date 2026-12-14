"""LLM Spend Auditor - PydanticAI version (the chosen framework; see DECISIONS.md).

Usage:
    python src/agent.py "Where are we wasting money on LLM calls?"
    python src/agent.py "Why is the chatbot so expensive?" --data tmp/r7/llm_calls.jsonl
    python src/agent.py --model claude/haiku
"""

from __future__ import annotations

import argparse
import asyncio
import functools
import json
import os
import sys
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Literal

from dotenv import load_dotenv
import httpx
from openai import AsyncOpenAI

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")
os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")

from pydantic import BaseModel, Field  # noqa: E402
from pydantic_ai import (Agent, DeferredToolRequests, DeferredToolResults, Tool, ToolDenied,  # noqa: E402
                         capture_run_messages)
from pydantic_ai.exceptions import AgentRunError, ModelAPIError, UsageLimitExceeded  # noqa: E402
from pydantic_ai.messages import ModelRequest, ModelResponse, TextPart, ToolCallPart, ToolReturnPart  # noqa: E402
from pydantic_ai.models.openai import OpenAIChatModel  # noqa: E402
from pydantic_ai.providers.openai import OpenAIProvider  # noqa: E402
from pydantic_ai.usage import UsageLimits  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
import tools  # noqa: E402
from prompts import AUDITOR_INSTRUCTIONS  # noqa: E402
from retry import RetryTransport  # noqa: E402
from run_trace import Trace, model_price  # noqa: E402

MAX_MODEL_REQUESTS = 12
GATEWAY_RETRIES = 3       # per model call, on top of the first try
GATEWAY_TIMEOUT_S = 90.0  # one model call; normal calls take 6-11 s
MAX_IDENTICAL_CALLS = 2   # 2nd identical tool call is refused with a hint; a 3rd stops the run
# Per-run budget (Week 2 Thu). A normal run is ~25k tokens / ~$0.15; "audit 65 features" was 151.6k / $0.78
# before Wed's fixes. Checked after every model step; on breach the run stops with a partial report.
MAX_RUN_TOKENS = int(os.getenv("RUN_MAX_TOKENS", "120000"))
# $0.25 at Sonnet prices = 1.6x the most expensive of 120 measured dev runs ($0.154). Until 2026-12-16 this
# was $0.50 at (wrongly assumed) Opus prices, i.e. the same effective limit.
MAX_RUN_COST_USD = float(os.getenv("RUN_MAX_COST_USD", "0.25"))
MAX_APPROVAL_ROUNDS = 3


class Finding(BaseModel):
    feature: str
    waste_type: Literal[tools.WASTE_TYPES]
    waste_usd: float = Field(description="Exactly the waste_usd returned by estimate_savings")
    fix: str


class Report(BaseModel):
    summary: str = Field(description="Short plain-English summary for the engineering lead")
    findings: list[Finding] = Field(description="Empty if no waste. Sorted by waste_usd, largest first")


def _args_key(name: str, args: dict) -> str:
    return name + json.dumps(args, sort_keys=True, default=str)


class LoopDetected(Exception):
    """The model kept repeating the same tool call; stop the run instead of burning tokens."""


class BudgetExceeded(Exception):
    """The run used more tokens or estimated dollars than its budget."""


def _instrument(fn, timings: dict[str, list[float]], live: bool, name: str | None = None):
    """Every tool call goes through here: timing for the trace, live printing, exceptions turned
    into error data, oversized results capped, and repeated identical calls refused, then stopped.
    `timings` is per run, so the number of earlier entries for a key = earlier identical calls."""
    name = name or fn.__name__

    @functools.wraps(fn)  # keeps the signature + docstring PydanticAI builds the tool schema from
    def wrapper(*args, **kwargs):
        if callable(live):  # the web UI passes a callback to show steps as they happen
            live(name, dict(kwargs))
        elif live:
            shown = ", ".join(f"{k}={v!r}" for k, v in kwargs.items())
            print(f"  -> {name}({shown})", flush=True)
        key = _args_key(name, kwargs)
        earlier = len(timings.get(key, []))
        if earlier >= MAX_IDENTICAL_CALLS:
            raise LoopDetected(f"{name}({kwargs}) called {earlier + 1} times with the same arguments")
        start = time.perf_counter()
        try:
            if earlier:  # tools are deterministic: a repeat can only return what the model already has
                return {"error": f"Repeated call: {name} was already called with these arguments "
                                 "and the result would be identical. Use the earlier result and move on.",
                        "repeat": earlier + 1}
            return tools.cap_result(fn(*args, **kwargs))
        except Exception as e:  # noqa: BLE001 - Week 2: a tool exception used to abort the whole run
            return tools.tool_error(name, e)
        finally:
            ms = round((time.perf_counter() - start) * 1000, 1)
            timings.setdefault(key, []).append(ms)
    return wrapper


READ_TOOLS = ("get_spend_summary", "get_call_stats", "scan_features", "get_pricing", "estimate_savings")


def build_agent(model_name: str | None = None, live: bool = False,
                timings: dict[str, list[float]] | None = None,
                drop_tools: tuple[str, ...] = ()) -> Agent[None, Report | DeferredToolRequests]:
    """`drop_tools` removes tools by name (used by the weakened-agent eval check)."""
    timings = {} if timings is None else timings
    agent_tools: list = [_instrument(getattr(tools, n), timings, live) for n in READ_TOOLS if n not in drop_tools]
    if "create_ticket" not in drop_tools:
        # The write goes through PydanticAI deferred approval: the run pauses, returns the pending
        # calls, a human approves/denies each one, and the run resumes. (Week 1 asked inside the tool,
        # which needed a lock because parallel tool calls raced for the terminal.)
        agent_tools.append(Tool(_instrument(tools.write_ticket, timings, live, name="create_ticket"),
                                name="create_ticket", requires_approval=True,
                                description="WRITE ACTION. Create a fix ticket for one finding. Only call when "
                                            "the user explicitly asks for tickets. A human approves each one."))
    # Retries are ours (src/retry.py): connection errors, timeouts, 429 and 5xx (e.g. subAPI's
    # 502 invalid_provider_output) get exponential backoff 0.5 s -> 1 s -> 2 s (+-10% jitter, or the
    # server's Retry-After), 3 retries. The OpenAI client's own retries are off so they don't stack.
    http = httpx.AsyncClient(transport=RetryTransport(retries=GATEWAY_RETRIES), timeout=GATEWAY_TIMEOUT_S)
    client = AsyncOpenAI(base_url=os.environ["OPENAI_BASE_URL"], api_key=os.environ["OPENAI_API_KEY"],
                         max_retries=0, timeout=GATEWAY_TIMEOUT_S, http_client=http)
    model = OpenAIChatModel(model_name or os.getenv("LLM_MODEL", "claude"),
                            provider=OpenAIProvider(openai_client=client))
    return Agent(
        model,
        instructions=AUDITOR_INSTRUCTIONS,
        output_type=[Report, DeferredToolRequests],
        tools=agent_tools,
    )


def _write_trace(trace: Trace, messages: list, timings: dict[str, list[float]]) -> list[str]:
    """Turn PydanticAI's message history into our step-by-step JSONL trace. Returns tool names called."""
    tool_names: list[str] = []
    args_by_call_id: dict[str, dict] = {}
    step, last_request_at = 0, None
    for msg in messages:
        if isinstance(msg, ModelRequest):
            stamps = [p.timestamp for p in msg.parts if getattr(p, "timestamp", None)]
            last_request_at = max(stamps) if stamps else last_request_at
            for part in msg.parts:
                if isinstance(part, ToolReturnPart) and part.tool_name != "final_result":
                    content = part.content if isinstance(part.content, dict) else {"result": part.content}
                    args = args_by_call_id.get(part.tool_call_id, {})
                    measured = timings.get(_args_key(part.tool_name, args)) or [None]
                    trace.tool_call(step, part.tool_name, args, content, latency_ms=measured.pop(0))
        elif isinstance(msg, ModelResponse):
            step += 1
            calls = [p for p in msg.parts if isinstance(p, ToolCallPart)]
            for c in calls:
                args_by_call_id[c.tool_call_id] = c.args_as_dict()
            latency = (int((msg.timestamp - last_request_at).total_seconds() * 1000)
                       if last_request_at and msg.timestamp else None)
            usage = SimpleNamespace(prompt_tokens=msg.usage.input_tokens, completion_tokens=msg.usage.output_tokens)
            text = " ".join(p.content for p in msg.parts if isinstance(p, TextPart))
            trace.model_call(step, latency, usage, [c.tool_name for c in calls], text)
            tool_names += [c.tool_name for c in calls if c.tool_name != "final_result"]
    return tool_names


def _partial_findings(messages: list) -> list[dict]:
    """Findings already priced by estimate_savings before a stop: a partial report, not a guess."""
    found = {}
    for msg in messages or []:
        for part in getattr(msg, "parts", []):
            c = getattr(part, "content", None)
            if isinstance(part, ToolReturnPart) and part.tool_name == "estimate_savings" and isinstance(c, dict) \
                    and "waste_usd" in c and c["waste_usd"] > 0:
                found[(c["feature"], c["waste_type"])] = {"feature": c["feature"], "waste_type": c["waste_type"],
                                                          "waste_usd": c["waste_usd"], "fix": c["suggested_fix"]}
    return sorted(found.values(), key=lambda f: f["waste_usd"], reverse=True)


def _result(trace: Trace, outcome: str, answer: str, findings: list[dict] | None, messages: list | None,
            timings: dict[str, list[float]]) -> dict:
    tool_names = _write_trace(trace, messages, timings) if messages else []
    summary = trace.finish(outcome, answer)
    return {
        "outcome": outcome,
        "answer": answer,
        "findings": findings,
        "tool_calls": tool_names,
        "model_calls": summary["model_calls"],
        "input_tokens": summary["prompt_tokens"],
        "output_tokens": summary["completion_tokens"],
        "latency_s": round(summary["total_latency_ms"] / 1000, 1),
        "est_cost_usd": summary["est_cost_usd"],
        "tool_latency_ms": summary["tool_latency_ms"],
        "trace_path": str(trace.path),
    }


def _stopped(trace: Trace, outcome: str, message: str, messages: list | None = None,
             timings: dict[str, list[float]] | None = None) -> dict:
    """A clean stop: same shape as a normal result, findings=None so evals can't mistake it for 'no waste'.
    Whatever happened before the stop (model calls, tool calls, tokens) is still written to the trace."""
    return _result(trace, outcome, message, None, messages, timings or {})


def ask_approval(call: ToolCallPart) -> bool:
    """Default approver for create_ticket. Uses tools.confirm, which evals replace with 'always no'."""
    a = call.args_as_dict()
    return tools.confirm(f"\n[approve] Create ticket for {a.get('feature')} / {a.get('waste_type')}: "
                         f"{a.get('summary')!r}? [y/N] ")


def _budget_check(model_name: str, max_tokens: int, max_cost: float):
    price = model_price(model_name)

    def check(usage) -> None:
        tokens = usage.input_tokens + usage.output_tokens
        cost = ((usage.input_tokens * price["input"] + usage.output_tokens * price["output"]) / 1e6
                if price else None)
        if tokens > max_tokens:
            raise BudgetExceeded(f"{tokens:,} tokens used, budget {max_tokens:,}")
        if cost is not None and cost > max_cost:
            raise BudgetExceeded(f"est. ${cost:.3f} used, budget ${max_cost:.2f}")
    return check


async def _drive(agent: Agent, check, **kwargs):
    """One agent run, checking the budget after every graph step. Returns (result, None) or
    (None, (exception, messages so far))."""
    with capture_run_messages() as messages:
        try:
            async with agent.iter(**kwargs) as agent_run:
                async for _node in agent_run:
                    check(agent_run.usage)
            return agent_run.result, None
        except Exception as e:  # noqa: BLE001 - classified by the caller
            return None, (e, list(messages))


async def _rounds(agent: Agent, check, question: str, model, approve, trace: Trace):
    """Run the agent; each time it pauses for write approval, ask the human about every pending
    call (one at a time) and resume. Returns (result, None) or (None, (exception, messages))."""
    limits = UsageLimits(request_limit=MAX_MODEL_REQUESTS)
    kwargs: dict = {"user_prompt": question, "model": model, "usage_limits": limits}
    result = None
    for _round in range(MAX_APPROVAL_ROUNDS + 1):
        result, failure = await _drive(agent, check, **kwargs)
        if failure or not isinstance(result.output, DeferredToolRequests):
            return result, failure
        decisions = DeferredToolResults()
        for call in result.output.approvals:
            ok = approve(call)
            trace.approval(call.tool_name, call.args_as_dict(), ok)
            decisions.approvals[call.tool_call_id] = True if ok else ToolDenied(
                "The human did not approve this ticket. Do not retry it; mention it in the summary.")
        kwargs = {"message_history": result.all_messages(), "deferred_tool_results": decisions,
                  "model": model, "usage_limits": limits, "usage": result.usage}
    return result, None


def run(question: str, model_name: str | None = None, verbose: bool = False, model=None,
        approve=None, drop_tools: tuple[str, ...] = (), max_tokens: int | None = None,
        max_cost_usd: float | None = None) -> dict:
    """Run the agent once. Returns answer, findings, tool calls, usage and the trace path.
    `model` replaces the gateway model (tests pass a scripted PydanticAI FunctionModel);
    `approve(call) -> bool` decides on each create_ticket call (default: ask at the terminal)."""
    model_name = model_name or os.getenv("LLM_MODEL", "claude")
    timings: dict[str, list[float]] = {}
    agent = build_agent(model_name, live=verbose, timings=timings, drop_tools=drop_tools)
    trace = Trace(question, model_name)
    approve = approve or ask_approval
    # Read the env at call time so evals (and the UI) can tighten the budget per run.
    max_tokens = max_tokens or int(os.getenv("RUN_MAX_TOKENS", MAX_RUN_TOKENS))
    max_cost_usd = max_cost_usd or float(os.getenv("RUN_MAX_COST_USD", MAX_RUN_COST_USD))
    check = _budget_check(model_name, max_tokens, max_cost_usd)

    # Pre-flight: if the log file is missing/empty there is nothing to audit; don't spend tokens finding out.
    status = tools.data_status()
    if not status["ok"]:
        return _stopped(trace, "no_data", status["error"])

    try:
        # All rounds (first run + resumes after approval) share ONE event loop: the gateway's HTTP
        # client is bound to the loop it first ran on (a second asyncio.run broke resumes).
        result, failure = asyncio.run(_rounds(agent, check, question, model, approve, trace))
    except BaseException as e:  # record crashes and Ctrl+C in the trace too, then re-raise
        trace.finish("error", f"{type(e).__name__}: {e}")
        raise
    if failure:
        return _classify(trace, *failure, timings)
    if isinstance(result.output, DeferredToolRequests):
        return _stopped(trace, "model_error", "Stopped: too many approval rounds.", result.all_messages(), timings)
    report: Report = result.output
    return _result(trace, "final_answer", report.summary, [f.model_dump() for f in report.findings],
                   result.all_messages(), timings)


def _classify(trace: Trace, e: Exception, messages: list, timings: dict[str, list[float]]) -> dict:
    """Turn a failed run into a clean stop with a clear reason (and a partial report for budgets)."""
    if isinstance(e, BudgetExceeded):
        partial = _partial_findings(messages)
        got = (f" Findings priced before the stop: " +
               "; ".join(f"{f['feature']} {f['waste_type']} ${f['waste_usd']:,.2f}" for f in partial)
               if partial else " No findings were priced before the stop.")
        return _result(trace, "budget_exceeded", f"Stopped: run budget reached ({e}).{got} "
                       "This is a partial report; narrow the question or raise RUN_MAX_TOKENS / RUN_MAX_COST_USD.",
                       partial, messages, timings)
    if isinstance(e, UsageLimitExceeded):
        return _result(trace, "budget_exceeded", f"Stopped: request limit reached ({e}). Partial report.",
                       _partial_findings(messages), messages, timings)
    if isinstance(e, LoopDetected):
        return _stopped(trace, "loop_detected", f"Stopped: the agent was repeating itself ({e}).", messages, timings)
    if isinstance(e, ModelAPIError):  # gateway down / still failing after retries with backoff
        base = os.environ.get("OPENAI_BASE_URL", "")
        return _stopped(trace, "gateway_error",
                        f"The model gateway at {base} did not answer after {GATEWAY_RETRIES} retries "
                        f"({type(e).__name__}: {str(e)[:200]}). Is subAPI running? In WSL: "
                        "cd ~/subAPI && npm start, then check: curl http://127.0.0.1:8787/v1/models",
                        messages, timings)
    if isinstance(e, AgentRunError):  # model misbehaved (e.g. invalid output after retries)
        return _stopped(trace, "model_error", f"Stopped: the model did not produce a valid report ({e}).",
                        messages, timings)
    trace.finish("error", f"{type(e).__name__}: {e}")
    raise e


def main() -> None:
    ap = argparse.ArgumentParser(description="Run the LLM Spend Auditor agent (PydanticAI).")
    ap.add_argument("question", nargs="?", default="Where are we wasting money on LLM calls?")
    ap.add_argument("--data", help="path to an llm_calls.jsonl file (default: data/llm_calls.jsonl)")
    ap.add_argument("--model", help="model name sent to the gateway (default: LLM_MODEL from .env)")
    args = ap.parse_args()
    if args.data:
        tools.set_data_path(args.data)

    print(f"Question: {args.question}")
    print("Investigating... (usually 15-30 s; each step waits for the model)\n", flush=True)
    out = run(args.question, args.model, verbose=True)
    if out["outcome"] != "final_answer":
        print(f"\n[stopped: {out['outcome']}] {out['answer']}\n(trace: {out['trace_path']})")
        if not out["findings"]:
            sys.exit(2)
    print("\n" + out["answer"])
    for f in out["findings"]:
        print(f"  {f['feature']:<18} {f['waste_type']:<16} ${f['waste_usd']:>8,.2f}  {f['fix']}")
    if not out["findings"]:
        print("  No significant waste found.")
    cost = (f"est. ${out['est_cost_usd']:.3f} on paid API" if out["est_cost_usd"] is not None
            else "cost n/a (model not in data/agent_model_prices.json)")
    print(f"\n--- {out['model_calls']} model calls, {len(out['tool_calls'])} tool calls | "
          f"{out['input_tokens']}+{out['output_tokens']} tokens | {out['latency_s']}s "
          f"(tools {out['tool_latency_ms']} ms) | {cost} | trace: {out['trace_path']}")


if __name__ == "__main__":
    main()
