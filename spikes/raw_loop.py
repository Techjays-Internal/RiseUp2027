"""Week 1 Tuesday: the hand-written agent loop, before any framework.

Kept as evidence for DECISIONS.md ("Raw agent loop"). Superseded by
pepsight/agent/graph.py (LangGraph) on 2026-12-04. Restored verbatim from commit
fda6d9c; it is not maintained and will not run as-is, because the tool registry
and trace interfaces changed when the agent moved to LangGraph.
"""

import json
import time
from dataclasses import dataclass
from typing import Any

import psycopg
from openai import OpenAI

from pepsight.agent.prompts import SYSTEM_PROMPT
from pepsight.llm import ModelConfig
from pepsight.tools.sql_tools import TOOL_SCHEMAS, ToolResult, execute_tool
from pepsight.tracing.trace import Trace

DEFAULT_MAX_STEPS = 12

FINISH_OUTCOMES = {
    "stop": "answered",
    "length": "truncated",
    "content_filter": "refused",
}


@dataclass
class AgentResult:
    answer: str
    outcome: str
    trace: Trace


def run_agent(
    question: str,
    client: OpenAI,
    conn: psycopg.Connection,
    config: ModelConfig,
    max_steps: int = DEFAULT_MAX_STEPS,
) -> AgentResult:
    trace = Trace(question=question, model=config.model)
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": question},
    ]

    for _ in range(max_steps):
        choice = _call_model(client, config, messages, trace)
        message = choice.message
        tool_calls = message.tool_calls or []

        if tool_calls:
            messages.append(_assistant_turn(message.content, tool_calls))
            messages.extend(_run_tools(conn, tool_calls, trace))
            continue

        outcome = FINISH_OUTCOMES.get(choice.finish_reason, f"stopped:{choice.finish_reason}")
        return _finish(trace, outcome, (message.content or "").strip())

    return _finish(
        trace,
        "max_steps",
        f"Stopped after {max_steps} model calls without reaching an answer.",
    )


def _call_model(
    client: OpenAI, config: ModelConfig, messages: list[dict[str, Any]], trace: Trace
) -> Any:
    started = time.perf_counter()
    response = client.chat.completions.create(
        model=config.model,
        messages=messages,
        tools=TOOL_SCHEMAS,
        reasoning_effort=config.effort,
    )
    choice = response.choices[0]
    trace.add_model_call((time.perf_counter() - started) * 1000, choice, response.usage)
    return choice


def _assistant_turn(content: str | None, tool_calls: list[Any]) -> dict[str, Any]:
    return {
        "role": "assistant",
        "content": content,
        "tool_calls": [
            {
                "id": call.id,
                "type": "function",
                "function": {
                    "name": call.function.name,
                    "arguments": call.function.arguments,
                },
            }
            for call in tool_calls
        ],
    }


def _run_tools(
    conn: psycopg.Connection, tool_calls: list[Any], trace: Trace
) -> list[dict[str, Any]]:
    results = []
    for call in tool_calls:
        started = time.perf_counter()
        tool_input, result = _execute(conn, call.function.name, call.function.arguments)
        latency_ms = (time.perf_counter() - started) * 1000
        trace.add_tool_call(
            latency_ms, call.function.name, tool_input, result.content, result.is_error
        )
        content = f"ERROR: {result.content}" if result.is_error else result.content
        results.append({"role": "tool", "tool_call_id": call.id, "content": content})
    return results


def _execute(
    conn: psycopg.Connection, name: str, raw_arguments: str
) -> tuple[dict[str, Any], ToolResult]:
    try:
        tool_input = json.loads(raw_arguments or "{}")
    except json.JSONDecodeError:
        return {}, ToolResult(
            f"Arguments were not valid JSON: {raw_arguments!r}", is_error=True
        )
    if not isinstance(tool_input, dict):
        return {}, ToolResult("Arguments must be a JSON object.", is_error=True)
    return tool_input, execute_tool(conn, name, tool_input)


def _finish(trace: Trace, outcome: str, answer: str) -> AgentResult:
    trace.outcome = outcome
    trace.answer = answer
    return AgentResult(answer=answer, outcome=outcome, trace=trace)
