"""Recova as a hand-rolled agent loop, no framework.

model call -> tool calls -> tool results -> model call ... until the model
answers in text. Every model call and tool call goes through the Harness
(recova/harness.py): retries, budgets, guards, context trimming.
"""

from __future__ import annotations

import json
from functools import partial

from openai import OpenAI

from . import config
from .harness import FALLBACK_TURN, NUDGE_END_CALL, Harness, StopCall, StopTurn
from .prompts import CALL_CONNECTED, system_prompt
from .tools import CallSession, openai_tools
from .trace import Trace

FALLBACK = FALLBACK_TURN  # kept for imports from week 1


class RawLoopAgent:
    impl = "raw"

    def __init__(self, session: CallSession, trace: Trace, harness: Harness | None = None):
        self.s = session
        self.trace = trace
        self.h = harness or Harness(session, trace)
        self.messages: list[dict] = [{"role": "system", "content": system_prompt(session)}]
        self.tools = openai_tools()
        # (endpoint name, model, client); the client's own retries are off: the harness retries.
        self.clients = [(name, model, OpenAI(base_url=base, api_key=key, max_retries=0, timeout=config.MODEL_TIMEOUT_S))
                        for name, base, key, model in config.endpoints()]

    def open_call(self) -> str:
        return self._turn(CALL_CONNECTED, borrower=False)

    def respond(self, borrower_text: str) -> str:
        self.trace.borrower(borrower_text)
        return self._turn(borrower_text, borrower=True)

    def _endpoints(self, view: list[dict]):
        return [(name, partial(c.chat.completions.create, model=model, messages=view, tools=self.tools))
                for name, model, c in self.clients]

    def _turn(self, user_text: str, borrower: bool) -> str:
        h = self.h
        h.start_turn(borrower, user_text if borrower else "")
        self.messages.append({"role": "user", "content": user_text})
        texts: list[str] = []
        final: str | None = None
        spoken: str | None = None  # a goodbye already given while the model is told to call end_call
        try:
            while True:
                resp, latency, ep = h.call_model(self._endpoints(h.trim(self.messages)))
                msg = resp.choices[0].message
                calls = msg.tool_calls or []
                usage = resp.usage
                h.log_model(latency, usage and usage.prompt_tokens, usage and usage.completion_tokens,
                            [{"name": c.function.name, "arguments": c.function.arguments} for c in calls],
                            msg.content, getattr(resp, "model", None) or config.MODEL, ep)
                if msg.content and msg.content.strip():
                    texts.append(msg.content)
                if not calls:
                    nudge = h.nudge_for(msg.content)
                    if nudge:  # empty reply, invented outage, or goodbye without end_call: one note to the model
                        if nudge == NUDGE_END_CALL:
                            spoken = msg.content.strip()
                        self.messages.append({"role": "assistant", "content": (msg.content or "").strip() or "..."})
                        self.messages.append({"role": "user", "content": nudge})
                        texts = []
                        continue
                    final = msg.content
                    self.messages.append({"role": "assistant", "content": (msg.content or "").strip()})
                    break
                self.messages.append({
                    "role": "assistant", "content": msg.content or "",
                    "tool_calls": [{"id": c.id, "type": "function",
                                    "function": {"name": c.function.name, "arguments": c.function.arguments}} for c in calls],
                })
                for c in calls:
                    try:
                        args = json.loads(c.function.arguments or "{}")
                    except json.JSONDecodeError:
                        result = h.bad_arguments(c.function.name, c.function.arguments or "")
                    else:
                        result = h.run_tool(c.function.name, args)
                    self.messages.append({"role": "tool", "tool_call_id": c.id, "content": json.dumps(result)})
                if h.stop_turn_reason:
                    raise StopTurn("loop", h.stop_turn_reason)
                if self.s.ended and msg.content and msg.content.strip():
                    break  # the closing line came with end_call: no extra model call needed
        except StopTurn as e:
            final, texts = h.stop_turn(e), []
        except StopCall as e:
            final, texts = h.stop_call(e), []
        text = spoken or h.reply(final, texts)
        h.said(text)
        self.trace.agent(text)
        h.save()
        return text
