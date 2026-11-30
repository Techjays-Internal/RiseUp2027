"""Wednesday spike #2 (time-box: 2h): OpenAI Agents SDK, running Claude via LiteLLM.

Same task as the raw loop, cut down: one lead, crm_lookup + match_service + score_lead, structured output.
Goal is to feel the framework, not to ship it. Record findings in DECISIONS.md.

  uv run --extra spikes python spikes/openai_agents_spike.py
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agents import Agent, Runner, function_tool, set_tracing_disabled  # noqa: E402
from agents.extensions.models.litellm_model import LitellmModel  # noqa: E402

from qualifier import config, tools  # noqa: E402
from qualifier.prompts import INLINE_SYSTEM_PROMPT, user_message  # noqa: E402
from qualifier.schema import AgentSubmission  # noqa: E402

set_tracing_disabled(True)  # its built-in tracing exports to OpenAI; we have no OpenAI key


@function_tool
def crm_lookup(email: str) -> dict:
    """Look up a contact in the CRM by email. Returns lead_id and the contact record."""
    return tools.crm_lookup(email)


@function_tool
def match_service(need: str) -> dict:
    """Find which of our services fits a need described in the lead's own words."""
    return tools.match_service(need)


@function_tool
def score_lead(email: str, lead_id: str = "", pain: bool = False, timeline: bool = False, budget: bool = False,
               asks_for_call: bool = False, service_id: str = "", service_fit: str = "none") -> dict:
    """Score a lead from the signals read in the message. Returns score, tier, owner and the email type."""
    return tools.score_lead(email, lead_id=lead_id, pain=pain, timeline=timeline, budget=budget,
                            asks_for_call=asks_for_call, service_id=service_id, service_fit=service_fit)


def main() -> None:
    # Cut-down task: the spike prints the agent's submission only (the full build adds finalize()).
    agent = Agent(
        name="lead-qualifier-spike",
        instructions=INLINE_SYSTEM_PROMPT,
        model=LitellmModel(model=f"anthropic/{config.MODEL}", api_key=os.environ["ANTHROPIC_API_KEY"]),
        tools=[crm_lookup, match_service, score_lead],
        output_type=AgentSubmission,
    )
    t0 = time.perf_counter()
    res = Runner.run_sync(agent, user_message(
        "jamie.reyes@vertexhillshipping.co.uk",
        "We re-key every shipment into finance by hand. Budget is approved and we want it integrated within 90 days. Can we set up a call?"),
        max_turns=config.MAX_STEPS)
    out = res.final_output_as(AgentSubmission)
    usage = sum((r.usage.input_tokens for r in res.raw_responses), 0), sum((r.usage.output_tokens for r in res.raw_responses), 0)
    print(out.model_dump_json(indent=2))
    print(f"\nmodel_calls={len(res.raw_responses)} tokens={usage[0]}+{usage[1]} latency={(time.perf_counter() - t0) * 1000:.0f}ms")


if __name__ == "__main__":
    main()
