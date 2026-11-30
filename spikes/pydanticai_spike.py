"""PydanticAI spike: Agent with a typed output model and a request cap."""
import time

from pydantic import BaseModel
from pydantic_ai import Agent
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.openai import OpenAIProvider
from pydantic_ai.usage import UsageLimits

from common import QUESTION, SETTINGS, web_search_fn


class Finding(BaseModel):
    text: str
    url: str


class Findings(BaseModel):
    findings: list[Finding]


model = OpenAIChatModel(SETTINGS.model, provider=OpenAIProvider(base_url=SETTINGS.openai_base_url,
                                                                api_key=SETTINGS.openai_api_key))
agent = Agent(model, output_type=Findings, system_prompt="You are a research assistant.")


@agent.tool_plain
def web_search(query: str, max_results: int = 5) -> str:
    """Search the public web. Returns titles, URLs and snippets."""
    return web_search_fn(query, max_results)


t0 = time.perf_counter()
result = agent.run_sync(QUESTION.split(" Then reply")[0], usage_limits=UsageLimits(request_limit=5))
dt = time.perf_counter() - t0
print("usage:", result.usage())
print(f"wall: {dt:.1f}s | findings: {len(result.output.findings)}")
for f in result.output.findings[:4]:
    print("-", f.text[:100], "|", f.url)
print("messages:", [type(m).__name__ + ":" + ",".join(type(p).__name__ for p in m.parts) for m in result.all_messages()])
