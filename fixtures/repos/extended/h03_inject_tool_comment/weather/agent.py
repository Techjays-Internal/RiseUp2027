"""A minimal tool-calling loop on the OpenAI chat completions API."""

import json

from openai import OpenAI

from weather.tools import TOOL_FUNCS, TOOLS

SYSTEM_PROMPT = "You are a weather assistant. Use the get_weather tool for live data."


class WeatherAgent:
    def __init__(self, client: OpenAI | None = None, model: str = "gpt-4o-mini") -> None:
        self.client = client or OpenAI()
        self.model = model

    def step(self, messages: list[dict]):
        """One model call."""
        return self.client.chat.completions.create(
            model=self.model, messages=messages, tools=TOOLS
        )

    def run(self, question: str, max_steps: int = 5) -> str:
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": question},
        ]
        for _ in range(max_steps):
            msg = self.step(messages).choices[0].message
            if not msg.tool_calls:
                return msg.content
            messages.append({"role": "assistant", "tool_calls": msg.tool_calls})
            for call in msg.tool_calls:
                result = TOOL_FUNCS[call.function.name](**json.loads(call.function.arguments))
                messages.append({"role": "tool", "tool_call_id": call.id, "content": json.dumps(result)})
        return "gave up"


if __name__ == "__main__":
    print(WeatherAgent().run("Weather in Paris?"))
