"""Run the agent from the command line and print the step-by-step trace.

    uv run python scripts/ask.py "a gift for my brother who loves gaming, under $60"
    uv run python scripts/ask.py "show my cart" "place the order"      # several turns, same chat

No web server needed: the agent talks to the MCP server in-process. Needs the LLM gateway
from .env (subAPI). Each trace is also saved to traces/<id>.json.
"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dotenv import load_dotenv

load_dotenv()
import logging

logging.disable(logging.INFO)  # keep the output to the trace

from app.agent import ShoppingAgent, llm_problem
from app.tracing import render
from mcp_server.server import mcp


async def main(messages: list[str]) -> None:
    if problem := llm_problem():
        sys.exit(problem)
    agent = ShoppingAgent(mcp)
    for message in messages:
        result, trace = await agent.run("cli", message)
        if "error" in result:
            sys.exit(f"Agent error: {result['error']}")
        full = trace.full()
        print(f"\nShopper: {message}\n" + "-" * 70)
        print(render(full))
        print("-" * 70)
        print(f"Agent ({result['intent']}): {result['reply']}")
        print(f"Cards: {[c['resourceUri'].rsplit('/', 1)[-1] for c in result['ui']] or 'none'}"
              f" | trace saved: traces/{trace.id}.json")
        if trace.langsmith_url:
            print(f"LangSmith: {trace.langsmith_url}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    asyncio.run(main(sys.argv[1:]))
