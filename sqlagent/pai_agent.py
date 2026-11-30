"""Framework trial B: the same agent in PydanticAI, with a typed final answer and typed tools.

Usage:  python -m sqlagent.pai_agent "your question"
"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from typing import Literal

from openai import AsyncOpenAI
from pydantic import BaseModel, Field
from pydantic_ai import Agent, RunContext, ToolOutput, UsageLimits
from pydantic_ai.exceptions import UsageLimitExceeded
from pydantic_ai.messages import ModelRequest, ModelResponse, ToolCallPart, ToolReturnPart
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.openai import OpenAIProvider

from .common import (GET_SCHEMA_DOC, RUN_SQL_DOC, SUBMIT_DOC, SYSTEM_PROMPT, QueryLog, finish,
                     step_limit_result, tool_get_schema, tool_run_sql)
from .config import settings
from .trace import Trace


class SubmitAnswer(BaseModel):
    status: Literal["answered", "needs_clarification", "cannot_answer", "refused"]
    answer: str
    sql: str | None = Field(None, description="The exact SQL that produced the answer (answered only).")


@dataclass
class Deps:
    log: QueryLog


def build(model: str) -> Agent[Deps, SubmitAnswer]:
    client = AsyncOpenAI(base_url=settings.llm_base_url, api_key=settings.llm_api_key, max_retries=0, timeout=150)
    agent = Agent(OpenAIChatModel(model, provider=OpenAIProvider(openai_client=client)),
                  deps_type=Deps, instructions=SYSTEM_PROMPT, retries=2,
                  output_type=ToolOutput(SubmitAnswer, name="submit_answer", description=SUBMIT_DOC))

    @agent.tool_plain(description=GET_SCHEMA_DOC)
    def get_schema() -> str:
        return tool_get_schema()

    @agent.tool(description=RUN_SQL_DOC)
    def run_sql(ctx: RunContext[Deps], sql: str) -> str:
        return tool_run_sql(sql, ctx.deps.log)

    return agent


def ask(question: str, model: str | None = None) -> dict:
    model = model or settings.llm_model
    log, trace = QueryLog(), Trace(question=question, model=model)
    agent = build(model)
    messages, result = [], None
    try:
        run = agent.run_sync(question, deps=Deps(log), usage_limits=UsageLimits(request_limit=settings.max_steps))
        out: SubmitAnswer = run.output
        result = finish(out.status, out.answer, out.sql, log)
        messages = run.all_messages()
    except UsageLimitExceeded:
        trace.note(settings.max_steps, "step limit reached")
    _record(trace, messages)
    result = result or step_limit_result()
    result["usage"] = trace.summary()
    result["trace_file"] = trace.save(result)
    return result


def _record(trace: Trace, messages: list) -> None:
    """Rebuild the step-by-step trace from PydanticAI's message history."""
    step, last_request_ts = 0, None
    for m in messages:
        if isinstance(m, ModelRequest):
            last_request_ts = getattr(m, "timestamp", None) or last_request_ts
            for p in m.parts:
                if isinstance(p, ToolReturnPart):
                    content = str(p.content)
                    summary = {"ok": not content.startswith("ERROR"), "chars": len(content)}
                    if content.startswith("ERROR"):
                        summary["error"] = content[:200]
                    trace.tool_call(step, p.tool_name, {}, 0, summary)
        elif isinstance(m, ModelResponse):
            step += 1
            ms = int((m.timestamp - last_request_ts).total_seconds() * 1000) if last_request_ts and m.timestamp else 0
            calls = [p for p in m.parts if isinstance(p, ToolCallPart)]
            trace.model_call(step, ms, m.usage.input_tokens or 0, m.usage.output_tokens or 0,
                             {"tool_calls": [{"name": c.tool_name, "arguments": c.args_as_json_str()} for c in calls]})


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit('usage: python -m sqlagent.pai_agent "your question"')
    out = ask(" ".join(sys.argv[1:]))
    print(json.dumps({k: v for k, v in out.items() if k != "rows"} | {"rows": out["rows"][:10]}, indent=2, default=str))
