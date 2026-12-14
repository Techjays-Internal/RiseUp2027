"""Framework spike: PepSight on Pydantic AI. Time-boxed throwaway, not production code."""

import os
import sys
import time

import psycopg
from dotenv import load_dotenv
from pydantic_ai import Agent, RunContext, UsageLimits
from pydantic_ai.messages import ModelResponse, ToolCallPart, ToolReturnPart
from pydantic_ai.models.openai import OpenAIChatModel, OpenAIChatModelSettings
from pydantic_ai.providers.openai import OpenAIProvider

from pepsight.agent.prompts import SYSTEM_PROMPT
from pepsight.db.connection import connect
from pepsight.tools import sql_tools

load_dotenv()

# 1. Model: point Pydantic AI's OpenAI-format model at subAPI
model = OpenAIChatModel(
    os.environ["PEPSIGHT_MODEL"],
    provider=OpenAIProvider(
        base_url=os.environ["PEPSIGHT_BASE_URL"],
        api_key=os.environ["PEPSIGHT_API_KEY"],
    ),
)

# 2. Agent: model + instructions + the type of the dependency tools receive
agent = Agent(
    model,
    deps_type=psycopg.Connection,
    instructions=SYSTEM_PROMPT,
    model_settings=OpenAIChatModelSettings(openai_reasoning_effort="medium"),
)


def _as_text(result: sql_tools.ToolResult) -> str:
    return f"ERROR: {result.content}" if result.is_error else result.content


# 3. Tools: plain functions; the schema comes from type hints + docstring
@agent.tool(strict=False)
def list_tables(ctx: RunContext[psycopg.Connection]) -> str:
    """List every table in the Pepcare public schema with its approximate row count.
    Call this first to find which tables might hold the data a question is about."""
    return _as_text(sql_tools.list_tables(ctx.deps))


@agent.tool(strict=False)
def run_query(ctx: RunContext[psycopg.Connection], sql: str) -> str:
    """Run one read-only PostgreSQL SELECT (or WITH ... SELECT) and return up to 50 rows.
    Use it to inspect structure via information_schema and to compute answers.
    Aggregate in SQL instead of fetching raw rows.

    Args:
        sql: A single SELECT or WITH statement.
    """
    return _as_text(sql_tools.run_query(ctx.deps, sql))


# 4. Trace: rebuild PepSight's step list from the framework's message history
def print_trace(messages: list) -> None:
    step = 0
    for message in messages:
        for part in message.parts:
            if isinstance(part, ToolReturnPart):
                step += 1
                first_line = str(part.content).splitlines()[0][:70]
                print(f"  #{step} tool   {part.tool_name}  -> {first_line}")
        if isinstance(message, ModelResponse):
            step += 1
            calls = [p.tool_name for p in message.parts if isinstance(p, ToolCallPart)]
            seconds = message.duration.total_seconds() if message.duration else 0
            print(
                f"  #{step} model  {seconds:.1f}s  in={message.usage.input_tokens} "
                f"out={message.usage.output_tokens}  asks={calls or 'final answer'}"
            )


# 5. Run: the whole loop is this one call
def main() -> None:
    question = sys.argv[1]
    started = time.perf_counter()
    with connect() as conn:
        result = agent.run_sync(
            question, deps=conn, usage_limits=UsageLimits(request_limit=12)
        )
    elapsed = time.perf_counter() - started

    print(result.output)
    print("\n--- trace ---")
    print_trace(result.all_messages())
    usage = result.usage
    print(
        f"\n{usage.requests} model calls, {usage.tool_calls} tool calls, "
        f"{usage.input_tokens} in / {usage.output_tokens} out tokens, {elapsed:.1f}s"
    )


if __name__ == "__main__":
    main()
