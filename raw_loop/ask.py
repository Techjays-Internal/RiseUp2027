"""Run the hand-written (no framework) agent loop and print its trace.

    uv run python raw_loop/ask.py "a gift for my brother who loves gaming, under $60" "add the first one"

Same MCP tools (in-process) and LLM gateway as the LangGraph agent; compare with scripts/ask.py.
"""

import asyncio
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dotenv import load_dotenv

load_dotenv()
logging.disable(logging.INFO)

from app.tracing import render, traces
from mcp_server.server import mcp
from raw_loop.agent import ShoppingAgent


async def main(messages: list[str]) -> None:
    agent = ShoppingAgent(mcp)
    for message in messages:
        trace = traces.start("chat", message, "raw-loop")
        result = await agent.chat("raw-loop", message, trace)
        trace.finish(reply=result["reply"])
        print(f"\nShopper: {message}\n" + "-" * 70)
        print(render(trace.full()))
        print("-" * 70)
        print(f"Agent ({result['intent']}): {result['reply']}")
        print(f"Tools: {result['steps'] or 'none'} | cards: {[c['resourceUri'].rsplit('/', 1)[-1] for c in result['ui']] or 'none'}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    asyncio.run(main(sys.argv[1:]))
