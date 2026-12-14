"""A scripted stand-in for the OpenAI client, used only by tests.

It replays a fixed list of tool-call turns for gather_evidence, then a fixed evaluation JSON,
so the graph's plumbing (routing, tool loop, guardrails, trace, interrupt/resume) can be
tested without a model key. It does not test model quality; the eval runner does that.
"""
from __future__ import annotations

import itertools
import json
from types import SimpleNamespace as NS

_ids = itertools.count(1)


def _resp(content: str = "", tool_calls: list[tuple[str, dict]] | None = None):
    tcs = [NS(id=f"call_{next(_ids)}", function=NS(name=n, arguments=json.dumps(a))) for n, a in (tool_calls or [])]
    msg = NS(content=content, tool_calls=tcs or None)
    return NS(choices=[NS(message=msg)], usage=NS(prompt_tokens=100, completion_tokens=20))


class FakeClient:
    def __init__(self, gather_turns: list[list[tuple[str, dict]]], evaluation: dict | str):
        self.gather_turns = list(gather_turns)
        self.evaluation = evaluation
        self.calls: list[dict] = []
        self.chat = NS(completions=NS(create=self._create))

    def _create(self, **kwargs):
        self.calls.append(kwargs)
        if kwargs.get("tools"):  # gather_evidence turn
            if self.gather_turns:
                return _resp(tool_calls=self.gather_turns.pop(0))
            return _resp("Evidence complete.")
        system = kwargs["messages"][0]["content"]
        if "Assess each criterion" in system:  # evaluate
            ev = self.evaluation
            return _resp(ev if isinstance(ev, str) else json.dumps(ev))
        return _resp("Summary: evidence gathered.")  # forced final gather turn
