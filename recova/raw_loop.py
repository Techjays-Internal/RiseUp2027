"""Recova as a hand-rolled agent loop, no framework.

model call -> tool calls -> tool results -> model call ... until the model
answers in text or MAX_STEPS model calls are used up.
"""

from __future__ import annotations

import json
import time

from openai import OpenAI

from . import config
from .prompts import CALL_CONNECTED, system_prompt
from .tools import CallSession, dispatch, openai_tools
from .trace import Trace

FALLBACK = "I'm sorry, I need to check something. A colleague will call you back shortly."


class RawLoopAgent:
    impl = "raw"

    def __init__(self, session: CallSession, trace: Trace):
        self.s = session
        self.trace = trace
        self.client = OpenAI(base_url=config.BASE_URL, api_key=config.API_KEY, max_retries=2, timeout=180)
        self.messages: list[dict] = [{"role": "system", "content": system_prompt(session)}]
        self.tools = openai_tools()

    def open_call(self) -> str:
        return self._turn(CALL_CONNECTED)

    def respond(self, borrower_text: str) -> str:
        self.trace.borrower(borrower_text)
        return self._turn(borrower_text)

    def _turn(self, user_text: str) -> str:
        self.messages.append({"role": "user", "content": user_text})
        for _ in range(config.MAX_STEPS):
            t0 = time.perf_counter()
            resp = self.client.chat.completions.create(model=config.MODEL, messages=self.messages, tools=self.tools)
            latency = (time.perf_counter() - t0) * 1000
            msg = resp.choices[0].message
            calls = msg.tool_calls or []
            usage = resp.usage
            self.trace.model_call(latency, usage and usage.prompt_tokens, usage and usage.completion_tokens,
                                  [{"name": c.function.name, "arguments": c.function.arguments} for c in calls], msg.content)
            if not calls:
                text = (msg.content or "").strip()
                self.messages.append({"role": "assistant", "content": text})
                self.trace.agent(text)
                return text
            self.messages.append({
                "role": "assistant", "content": msg.content or "",
                "tool_calls": [{"id": c.id, "type": "function",
                                "function": {"name": c.function.name, "arguments": c.function.arguments}} for c in calls],
            })
            for c in calls:
                try:
                    args = json.loads(c.function.arguments or "{}")
                except json.JSONDecodeError:
                    args, result = {}, {"ok": False, "error": "Arguments were not valid JSON."}
                else:
                    t1 = time.perf_counter()
                    result = dispatch(self.s, c.function.name, args)
                    self.trace.tool_call(c.function.name, args, result, (time.perf_counter() - t1) * 1000)
                self.messages.append({"role": "tool", "tool_call_id": c.id, "content": json.dumps(result)})
        self.trace.note(f"max steps ({config.MAX_STEPS}) reached; stopping this turn")
        self.trace.agent(FALLBACK)
        return FALLBACK
