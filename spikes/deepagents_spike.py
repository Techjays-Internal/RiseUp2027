"""Wednesday spike #1 (time-box: 2h): LangChain Deep Agents.

Same cut-down task as spikes/openai_agents_spike.py so the two are comparable.
The full build lives in qualifier/deep_agent.py; this file is the throwaway spike.

  uv run python spikes/deepagents_spike.py
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from deepagents import create_deep_agent  # noqa: E402

from qualifier import config, tools  # noqa: E402
from qualifier.prompts import INLINE_SYSTEM_PROMPT, user_message  # noqa: E402
from qualifier.schema import AgentSubmission  # noqa: E402


def main() -> None:
    # Plain functions become tools: schema is generated from type hints + docstring.
    # Cut-down task: the spike prints the agent's submission only (the full build adds finalize()).
    agent = create_deep_agent(
        model=f"anthropic:{config.MODEL}",
        tools=[tools.crm_lookup, tools.match_service, tools.score_lead],
        system_prompt=INLINE_SYSTEM_PROMPT,
        response_format=AgentSubmission,
    )
    t0 = time.perf_counter()
    state = agent.invoke({"messages": [{"role": "user", "content": user_message(
        "jamie.reyes@vertexhillshipping.co.uk",
        "We re-key every shipment into finance by hand. Budget is approved and we want it integrated within 90 days. Can we set up a call?")}]},
        config={"recursion_limit": config.MAX_STEPS * 4})
    print(state["structured_response"].model_dump_json(indent=2))
    ai = [m for m in state["messages"] if m.type == "ai"]
    tin = sum((m.usage_metadata or {}).get("input_tokens", 0) for m in ai)
    tout = sum((m.usage_metadata or {}).get("output_tokens", 0) for m in ai)
    print(f"\nmodel_calls={len(ai)} tokens={tin}+{tout} latency={(time.perf_counter() - t0) * 1000:.0f}ms")


if __name__ == "__main__":
    main()
