"""Framework spike (Week 1 Thursday): PydanticAI through SubAPI.

Tests what matters for RunDoctor: tools + a typed (Pydantic) answer in one agent run.
Not part of the product, so not in requirements.txt. To run it:
  pip install "pydantic-ai-slim[openai]"

Usage:  python -m spikes.pydanticai_spike RUN-0007
"""

import sys
import time

from pydantic import BaseModel
from pydantic_ai import Agent
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.openai import OpenAIProvider

from rundoctor.config import llm_settings
from rundoctor.tools import PORTAL_SPEC, get_screenshot_text, get_timeline


class Answer(BaseModel):
    category: str
    failing_step: int
    root_cause: str
    confidence: float


cfg = llm_settings()
model = OpenAIChatModel(cfg["model"], provider=OpenAIProvider(base_url=cfg["base_url"],
                                                              api_key=cfg["api_key"]))
agent = Agent(
    model,
    output_type=Answer,
    tools=[get_timeline, get_screenshot_text],  # plain functions: schemas come from type hints
    instructions=f"Diagnose a failed RPA run. {PORTAL_SPEC} Categories: OCR_MISREAD, "
                 "DATE_FORMAT, POPUP_BLOCKED, INSUFFICIENT_EVIDENCE.",
)

if __name__ == "__main__":
    run_id = sys.argv[1] if len(sys.argv) > 1 else "RUN-0007"
    t0 = time.perf_counter()
    result = agent.run_sync(f"Diagnose failed run {run_id}.")
    print(result.output)
    print("usage:", result.usage())
    print(f"{time.perf_counter() - t0:.1f}s, messages: {len(result.all_messages())}")
