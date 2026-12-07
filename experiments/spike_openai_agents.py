"""Wednesday spike 1: OpenAI Agents SDK against SubAPI (Chat Completions only). One tool + structured output.
Needs: pip install openai-agents (not in requirements.txt; only this spike uses it)
Run: python experiments/spike_openai_agents.py
"""
import asyncio
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from agents import Agent, AgentOutputSchema, OpenAIChatCompletionsModel, Runner, function_tool, set_tracing_disabled
from dotenv import load_dotenv
from openai import AsyncOpenAI
from pydantic import BaseModel

from warrantylens import tools


class Answer(BaseModel):
    claim_id: str
    part_number: str | None
    mechanic_note: str


async def main():
    load_dotenv()
    set_tracing_disabled(True)  # default exporter sends traces to OpenAI
    # SubAPI rejects strict schemas, so tools and output are built with strict mode off.
    client = AsyncOpenAI(base_url=os.environ["OPENAI_BASE_URL"], api_key=os.environ["OPENAI_API_KEY"], max_retries=0)
    model = OpenAIChatCompletionsModel(model=os.environ["OPENAI_MODEL"], openai_client=client)
    for output_type in (None, Answer):
        agent = Agent(name="spike", instructions="Look up the claim and report it.", model=model,
                      tools=[function_tool(tools.get_claim, strict_mode=False)],
                      output_type=AgentOutputSchema(output_type, strict_json_schema=False) if output_type else None)
        try:
            result = await Runner.run(agent, "Claim W-1001", max_turns=4)
            print(f"output_type={output_type}: OK ->", result.final_output)
            print("  usage:", result.context_wrapper.usage)
        except Exception as e:
            print(f"output_type={output_type}: FAILED -> {type(e).__name__}: {str(e)[:300]}")


asyncio.run(main())
