"""LLM Spend Auditor - PydanticAI version (the chosen framework; see DECISIONS.md).

Usage:
    python src/agent.py "Where are we wasting money on LLM calls?"
    python src/agent.py "Why is the chatbot so expensive?" --data tmp/r7/llm_calls.jsonl
    python src/agent.py --model claude/haiku
"""

from __future__ import annotations

import argparse
import functools
import os
import sys
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Literal

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")
os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")

from pydantic import BaseModel, Field  # noqa: E402
from pydantic_ai import Agent  # noqa: E402
from pydantic_ai.messages import ModelRequest, ModelResponse, TextPart, ToolCallPart, ToolReturnPart  # noqa: E402
from pydantic_ai.models.openai import OpenAIChatModel  # noqa: E402
from pydantic_ai.providers.openai import OpenAIProvider  # noqa: E402
from pydantic_ai.usage import UsageLimits  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
import tools  # noqa: E402
from prompts import AUDITOR_INSTRUCTIONS  # noqa: E402
from run_trace import Trace  # noqa: E402

MAX_MODEL_REQUESTS = 12


class Finding(BaseModel):
    feature: str
    waste_type: Literal["overkill_model", "no_prompt_cache", "retry_storm"]
    waste_usd: float = Field(description="Exactly the waste_usd returned by estimate_savings")
    fix: str


class Report(BaseModel):
    summary: str = Field(description="Short plain-English summary for the engineering lead")
    findings: list[Finding] = Field(description="Empty if no waste. Sorted by waste_usd, largest first")


def _live(fn):
    """Print each tool call as it happens, so a demo never looks frozen."""
    @functools.wraps(fn)  # keeps the signature + docstring PydanticAI builds the tool schema from
    def wrapper(*args, **kwargs):
        shown = ", ".join(f"{k}={v!r}" for k, v in kwargs.items())
        print(f"  -> {fn.__name__}({shown})", flush=True)
        return fn(*args, **kwargs)
    return wrapper


def build_agent(model_name: str | None = None, live: bool = False) -> Agent[None, Report]:
    agent_tools = [tools.get_spend_summary, tools.get_call_stats, tools.get_pricing,
                   tools.estimate_savings, tools.create_ticket]
    model = OpenAIChatModel(
        model_name or os.getenv("LLM_MODEL", "claude"),
        provider=OpenAIProvider(base_url=os.environ["OPENAI_BASE_URL"], api_key=os.environ["OPENAI_API_KEY"]),
    )
    return Agent(
        model,
        instructions=AUDITOR_INSTRUCTIONS,
        output_type=Report,
        tools=[_live(t) for t in agent_tools] if live else agent_tools,
    )


def _write_trace(trace: Trace, messages: list) -> list[str]:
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
                    trace.tool_call(step, part.tool_name, args_by_call_id.get(part.tool_call_id, {}),
                                    content, latency_ms=None)  # local tools take milliseconds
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


def run(question: str, model_name: str | None = None, verbose: bool = False) -> dict:
    """Run the agent once. Returns answer, findings, tool calls, usage and the trace path."""
    model_name = model_name or os.getenv("LLM_MODEL", "claude")
    agent = build_agent(model_name, live=verbose)
    trace = Trace(question, model_name)
    try:
        result = agent.run_sync(question, usage_limits=UsageLimits(request_limit=MAX_MODEL_REQUESTS))
    except BaseException as e:  # record crashes and Ctrl+C in the trace too, then re-raise
        trace.finish("error", f"{type(e).__name__}: {e}")
        raise
    tool_names = _write_trace(trace, result.all_messages())
    report: Report = result.output
    summary = trace.finish("final_answer", report.summary)
    return {
        "answer": report.summary,
        "findings": [f.model_dump() for f in report.findings],
        "tool_calls": tool_names,
        "model_calls": summary["model_calls"],
        "input_tokens": summary["prompt_tokens"],
        "output_tokens": summary["completion_tokens"],
        "latency_s": round(summary["total_latency_ms"] / 1000, 1),
        "trace_path": str(trace.path),
    }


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
    print("\n" + out["answer"])
    for f in out["findings"]:
        print(f"  {f['feature']:<18} {f['waste_type']:<16} ${f['waste_usd']:>8,.2f}  {f['fix']}")
    if not out["findings"]:
        print("  No significant waste found.")
    print(f"\n--- {out['model_calls']} model calls, {len(out['tool_calls'])} tool calls | "
          f"{out['input_tokens']}+{out['output_tokens']} tokens | {out['latency_s']}s | trace: {out['trace_path']}")


if __name__ == "__main__":
    main()
