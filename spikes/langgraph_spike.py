"""Framework spike: PepSight on LangGraph. Time-boxed throwaway, not production code."""

import os
import sys
import time

import psycopg
from dotenv import load_dotenv
from langchain_core.tools import tool
from langchain_openai import ChatOpenAI
from langgraph.prebuilt import create_react_agent

from pepsight.agent.prompts import SYSTEM_PROMPT
from pepsight.db.connection import connect
from pepsight.tools import sql_tools

load_dotenv()


def _as_text(result: sql_tools.ToolResult) -> str:
    return f"ERROR: {result.content}" if result.is_error else result.content


# 1. Model: LangChain's OpenAI chat model pointed at subAPI
def build_model() -> ChatOpenAI:
    return ChatOpenAI(
        model=os.environ["PEPSIGHT_MODEL"],
        openai_api_base=os.environ["PEPSIGHT_BASE_URL"],
        api_key=os.environ["PEPSIGHT_API_KEY"],
        reasoning_effort="medium",
        max_retries=0,
        timeout=150,
    )


# 2. Tools: plain functions; the connection is captured by closure
def build_tools(conn: psycopg.Connection) -> list:
    @tool
    def list_tables() -> str:
        """List every table in the Pepcare public schema with its approximate row count.
        Call this first to find which tables might hold the data a question is about."""
        return _as_text(sql_tools.list_tables(conn))

    @tool
    def run_query(sql: str) -> str:
        """Run one read-only PostgreSQL SELECT (or WITH ... SELECT) and return up to 50
        rows. Use it to inspect structure via information_schema and to compute answers.
        Aggregate in SQL instead of fetching raw rows.

        Args:
            sql: A single SELECT or WITH statement.
        """
        return _as_text(sql_tools.run_query(conn, sql))

    return [list_tables, run_query]


# 3. Trace: rebuild PepSight's step list from the graph's message list
def print_trace(messages: list) -> dict:
    totals = {"model_calls": 0, "tool_calls": 0, "input": 0, "output": 0}
    for step, message in enumerate(messages[1:], start=1):
        if message.type == "ai":
            usage = message.usage_metadata or {}
            calls = [c["name"] for c in message.tool_calls]
            totals["model_calls"] += 1
            totals["input"] += usage.get("input_tokens", 0)
            totals["output"] += usage.get("output_tokens", 0)
            print(
                f"  #{step} model  in={usage.get('input_tokens')} "
                f"out={usage.get('output_tokens')}  asks={calls or 'final answer'}"
            )
        elif message.type == "tool":
            totals["tool_calls"] += 1
            first_line = str(message.content).splitlines()[0][:70]
            print(f"  #{step} tool   {message.name}  -> {first_line}")
    return totals


# 4. Run: build the prebuilt ReAct graph and invoke it
def main() -> None:
    question = sys.argv[1]
    started = time.perf_counter()
    with connect() as conn:
        agent = create_react_agent(build_model(), build_tools(conn), prompt=SYSTEM_PROMPT)
        state = agent.invoke(
            {"messages": [("user", question)]}, config={"recursion_limit": 25}
        )
    elapsed = time.perf_counter() - started

    messages = state["messages"]
    print(messages[-1].content)
    print("\n--- trace ---")
    t = print_trace(messages)
    print(
        f"\n{t['model_calls']} model calls, {t['tool_calls']} tool calls, "
        f"{t['input']} in / {t['output']} out tokens, {elapsed:.1f}s"
    )


if __name__ == "__main__":
    main()
