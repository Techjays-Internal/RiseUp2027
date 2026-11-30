"""The same agent on PydanticAI.

The framework owns the loop, the tool schemas (generated from the type hints
below) and the message bookkeeping. The tools still go through
tools.execute_tool, so validation and guardrails are identical to the
hand-written loop and the two can be compared on the same golden set.
"""
from __future__ import annotations

import asyncio
import os
import time
from dataclasses import dataclass
from typing import Literal, Optional

os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")

from openai import AsyncOpenAI  # noqa: E402
from pydantic_ai import Agent, RunContext, Tool  # noqa: E402
from pydantic_ai.exceptions import UsageLimitExceeded  # noqa: E402
from pydantic_ai.messages import ModelRequest, ModelResponse, TextPart, ToolCallPart, UserPromptPart  # noqa: E402
from pydantic_ai.models.openai import OpenAIChatModel  # noqa: E402
from pydantic_ai.providers.openai import OpenAIProvider  # noqa: E402
from pydantic_ai.usage import UsageLimits  # noqa: E402

from .prompt import system_prompt  # noqa: E402
from .raw_agent import HISTORY_TURNS, RunResult  # noqa: E402
from .tools import ToolContext, execute_tool  # noqa: E402
from .trace import Trace  # noqa: E402

Category = Literal["food", "groceries", "transport", "shopping", "bills", "entertainment",
                   "health", "salary", "transfer", "other"]


@dataclass
class Deps:
    ctx: ToolContext
    trace: Trace


def _call(run: RunContext[Deps], name: str, args: dict) -> dict:
    """Run a tool through the shared validator and record it in the trace."""
    args = {k: v for k, v in args.items() if v is not None}
    started = time.perf_counter()
    _, result = execute_tool(run.deps.ctx, name, args)
    run.deps.trace.tool_call(name, args, result, int((time.perf_counter() - started) * 1000))
    return result


def parse_bank_sms(run: RunContext[Deps], text: str) -> dict:
    """Extract amount, debit/credit type, merchant and date from a pasted bank SMS or alert.
    Call this first whenever the user pastes a bank message. It does not save anything.

    Args:
        text: The full bank message, unchanged.
    """
    return _call(run, "parse_bank_sms", {"text": text})


def add_transaction(run: RunContext[Deps], amount: float, type: Literal["expense", "income"],
                    category: Category, merchant: Optional[str] = None, date: Optional[str] = None,
                    note: Optional[str] = None) -> dict:
    """Save one expense or income. The amount must come from the user's message or from
    parse_bank_sms; never estimate it.

    Args:
        amount: Rupees, greater than zero.
        type: expense or income.
        category: One of the allowed categories.
        merchant: Shop, person or payer, if known.
        date: YYYY-MM-DD. Defaults to today.
        note: Optional short note.
    """
    return _call(run, "add_transaction", {"amount": amount, "type": type, "category": category,
                                          "merchant": merchant, "date": date, "note": note})


def get_summary(run: RunContext[Deps], start_date: str, end_date: str) -> dict:
    """Totals for a date range (inclusive): total expense, total income, net, expense by
    category, and the transactions. Use it for every question about spending or income.

    Args:
        start_date: YYYY-MM-DD
        end_date: YYYY-MM-DD
    """
    return _call(run, "get_summary", {"start_date": start_date, "end_date": end_date})


# SubAPI rejects function.strict=true, which PydanticAI sends by default for OpenAI models.
# sequential=True: one tool at a time, so a write always finishes before the read that follows it.
TOOLS = [Tool(f, takes_ctx=True, strict=False, sequential=True)
         for f in (parse_bank_sms, add_transaction, get_summary)]


def _to_messages(history: list[dict]) -> list:
    messages = []
    for turn in history:
        if turn["role"] == "user":
            messages.append(ModelRequest(parts=[UserPromptPart(content=turn["content"])]))
        else:
            messages.append(ModelResponse(parts=[TextPart(content=turn["content"])]))
    return messages


async def _run(user_message, ctx, settings, history, echo, model) -> RunResult:
    trace = Trace(agent="pydantic", model=settings.model, user_message=user_message, echo=echo)
    ctx.ground(user_message)
    for turn in history:
        if turn["role"] == "user":
            ctx.ground(turn["content"])

    client = None
    if model is None:
        client = AsyncOpenAI(base_url=settings.base_url, api_key=settings.api_key,
                             max_retries=0, timeout=settings.timeout_s)
        model = OpenAIChatModel(settings.model, provider=OpenAIProvider(openai_client=client))
    agent = Agent(model, deps_type=Deps, tools=TOOLS, instructions=system_prompt(ctx.today))

    try:
        async with agent.iter(user_message, deps=Deps(ctx, trace), message_history=_to_messages(history),
                              usage_limits=UsageLimits(request_limit=settings.max_steps)) as agent_run:
            node = agent_run.next_node
            while not Agent.is_end_node(node):
                started = time.perf_counter()
                following = await agent_run.next(node)
                if Agent.is_model_request_node(node):
                    response = following.model_response
                    calls = [{"name": p.tool_name, "arguments": p.args}
                             for p in response.parts if isinstance(p, ToolCallPart)]
                    text = "".join(p.content for p in response.parts if isinstance(p, TextPart)) or None
                    trace.model_call(int((time.perf_counter() - started) * 1000),
                                     {"prompt_tokens": response.usage.input_tokens,
                                      "completion_tokens": response.usage.output_tokens}, text, calls)
                node = following
            answer = (agent_run.result.output or "").strip() or "(The model returned an empty answer.)"
            trace.finish(answer, "done")
            return RunResult(answer, "done", trace)
    except UsageLimitExceeded:
        answer = (f"I stopped after {settings.max_steps} steps without finishing. "
                  "Anything already recorded is listed in the trace.")
        trace.finish(answer, "max_steps")
        return RunResult(answer, "max_steps", trace)
    except Exception as exc:  # network, HTTP and provider errors: report, never crash the chat
        detail = " ".join(str(exc).split())[:300]
        trace.error(f"{exc.__class__.__name__}: {detail}")
        answer = f"I could not complete the model call, so nothing more was done. ({exc.__class__.__name__})"
        trace.finish(answer, "error")
        return RunResult(answer, "error", trace)
    finally:
        if client is not None:
            await client.close()


def run(user_message: str, ctx: ToolContext, settings, history: list[dict] | None = None,
        llm=None, echo: bool = True, model=None) -> RunResult:
    history = (history or [])[-HISTORY_TURNS:]
    return asyncio.run(_run(user_message, ctx, settings, history, echo, model))
