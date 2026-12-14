"""Wednesday spike 2: PydanticAI against SubAPI (Chat Completions only). One tool + structured output.
Run: python experiments/spike_pydantic_ai.py
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dotenv import load_dotenv
from openai import AsyncOpenAI
from pydantic import BaseModel
from pydantic_ai import Agent, Tool, ToolOutput
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.openai import OpenAIProvider

from warrantylens import tools


class Answer(BaseModel):
    claim_id: str
    part_number: str | None
    mechanic_note: str


def main():
    load_dotenv()
    # SubAPI rejects strict schemas, so tools and output are built with strict mode off.
    client = AsyncOpenAI(base_url=os.environ["OPENAI_BASE_URL"], api_key=os.environ["OPENAI_API_KEY"], max_retries=0)
    model = OpenAIChatModel(os.environ["OPENAI_MODEL"], provider=OpenAIProvider(openai_client=client))
    for output_type in (str, Answer):
        agent = Agent(model, instructions="Look up the claim and report it.", tools=[Tool(tools.get_claim, strict=False)],
                      output_type=ToolOutput(output_type, strict=False) if output_type is not str else str)
        try:
            result = agent.run_sync("Claim W-1001")
            print(f"output_type={output_type}: OK ->", result.output)
            print("  usage:", result.usage())
        except Exception as e:
            print(f"output_type={output_type}: FAILED -> {type(e).__name__}: {str(e)[:300]}")


main()
