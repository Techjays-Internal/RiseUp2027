"""Framework spike (Week 1 Wednesday): the same loop + tools in Pydantic AI.

Compared against the LangGraph agent before choosing a framework. Uses the same
tool handlers and tracer, so the only thing that changes is the framework.

  uv run --group spike python -m spikes.pydantic_ai_spike "your message"
"""

from __future__ import annotations

import os
import sys

os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")  # quiet the Logfire banner

from pydantic_ai import Agent, RunContext
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.openai import OpenAIProvider

from support_agent.agents.prompts import RAW_LOOP
from support_agent.config import get_settings
from support_agent.observability.tracing import Tracer
from support_agent.store.seed import ensure_db
from support_agent.tools import Session, call_tool


def build_agent(settings) -> Agent[Session, str]:
    model = OpenAIChatModel(settings.agent_model,
                            provider=OpenAIProvider(base_url=settings.llm_base_url, api_key=settings.llm_api_key))
    agent = Agent(model, deps_type=Session, instructions=RAW_LOOP.format(today=settings.store_today))

    @agent.tool
    def verify_customer(ctx: RunContext[Session], email: str, phone_last4: str) -> dict:
        """Verify the customer's identity with email and last 4 phone digits."""
        return call_tool(ctx.deps, "verify_customer", {"email": email, "phone_last4": phone_last4})

    @agent.tool
    def get_order(ctx: RunContext[Session], order_id: str) -> dict:
        """Get one order's details for the verified customer."""
        return call_tool(ctx.deps, "get_order", {"order_id": order_id})

    return agent


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    message = sys.argv[1] if len(sys.argv) > 1 else (
        "I'm Emily, emily.carter@example.com, phone ends 4471. What's the status of order A1001?")
    s = get_settings()
    ensure_db(s.db_path, s.store_today)
    tracer = Tracer(s.trace_dir, mode="spike_pydantic_ai", model=s.agent_model,
                    price_in=s.price_input_per_mtok, price_out=s.price_output_per_mtok)
    session = Session(db_path=s.db_path, today=s.store_today, tracer=tracer)
    try:
        result = build_agent(s).run_sync(message, deps=session)
    except Exception as e:  # record what broke; that is the point of a spike
        tracer.log("error", where="pydantic_ai", message=f"{type(e).__name__}: {e}")
        tracer.end(status="error")
        print(f"Spike failed: {type(e).__name__}: {e}")
        return 1
    usage = result.usage
    tracer.log("agent_reply", text=result.output)
    tracer.log("framework_usage", requests=usage.requests, input_tokens=usage.input_tokens,
               output_tokens=usage.output_tokens)
    tracer.end()
    print(result.output)
    print(f"\n  pydantic-ai usage: {usage.requests} requests, {usage.input_tokens} in / "
          f"{usage.output_tokens} out tokens | tool calls traced: {tracer.totals['tool_calls']} | "
          f"trace: {tracer.path.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
