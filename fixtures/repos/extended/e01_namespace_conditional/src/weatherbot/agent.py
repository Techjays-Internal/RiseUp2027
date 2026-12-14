"""Weather agent whose step method is chosen at runtime."""

import json
import os
import types

try:
    from openai import OpenAI

    HAVE_OPENAI = True
except ImportError:
    HAVE_OPENAI = False

    class OpenAI:  # fallback stub
        def __init__(self, *args, **kwargs):
            raise RuntimeError("openai is not installed; use offline mode")

from weatherbot.tools import TOOL_FUNCS, TOOLS

MODEL = os.environ.get("WEATHER_MODEL", "gpt-4o-mini")


class WeatherAgent:
    def __init__(self, client=None, mode: str | None = None) -> None:
        self.client = client
        if mode is None:
            mode = "remote" if HAVE_OPENAI and os.environ.get("OPENAI_API_KEY") else "offline"
        self._step = getattr(self, f"_step_{mode}")

    def _step_remote(self, messages: list[dict]):
        if self.client is None:
            self.client = OpenAI()
        resp = self.client.chat.completions.create(model=MODEL, messages=messages, tools=TOOLS)
        return resp.choices[0].message

    def _step_offline(self, messages: list[dict]):
        last = messages[-1]
        if last["role"] == "tool":
            return types.SimpleNamespace(content=f"Report: {last['content']}", tool_calls=None)
        city = last["content"].rstrip("?. ").split()[-1]
        fn = types.SimpleNamespace(name="fetch_weather", arguments=json.dumps({"city": city}))
        call = types.SimpleNamespace(id="offline-1", function=fn)
        return types.SimpleNamespace(content=None, tool_calls=[call])

    def run(self, question: str, max_turns: int = 4) -> str:
        messages = [{"role": "user", "content": question}]
        for _ in range(max_turns):
            msg = self._step(messages)
            if not msg.tool_calls:
                return msg.content
            messages.append({"role": "assistant", "content": msg.content or ""})
            for call in msg.tool_calls:
                out = TOOL_FUNCS[call.function.name](**json.loads(call.function.arguments))
                messages.append({"role": "tool", "tool_call_id": call.id, "content": out})
        return "turn limit"


if __name__ == "__main__":
    print(WeatherAgent().run("What is the weather in Lisbon?"))
