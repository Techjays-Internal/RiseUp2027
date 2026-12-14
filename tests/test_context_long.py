"""The context trim on a real-size transcript, at the default cap.

No golden case passes the 60,000-character default (the largest peaks
near 7,300), so a fake model asks for the widest windows the tools
allow, then for a second look at each day. The FileStore outputs push
the conversation past the cap on the last call; the trim must cut the
older similar-day rows, keep the latest results whole, still answer,
and show trimmed_chars in the trace file.
"""

from __future__ import annotations

import json

import pytest

from agent import context, graph, guards, raw_loop
from agent.llm import ScriptedModel
from agent.prompts import system_prompt
from tests import test_parity
from tests.test_loop_guard import FIVE_DAYS

store = test_parity.store  # one shared file store, as in test_parity

# The widest arguments the tools accept (agent.tool_guard.ARG_LIMITS).
WIDE = {"find_similar_days": {"k": 30}, "get_past_errors": {"window_days": 120}}


class _Wide(ScriptedModel):
    """Scripted model that asks for wide windows and a second look.

    Turn 2 asks get_past_errors over 120 days and find_similar_days
    with k=30 for each of the five days; turn 3 asks find_similar_days
    again with k=29 (a new call, so the loop guard lets it run); turn
    4 answers. That is 20 tool calls, the default limit. `seen` is the
    conversation of the last call, as sent.
    """

    def respond(self, system, messages, tools):
        """Answer as the scripted model, with wider calls and one more turn."""
        self.seen = messages
        turn = super().respond(system, messages, tools)
        if turn.stop_reason == "end_turn" and len(messages) == 5:
            days = [c["input"]["date"] for c in self._calls(messages) if "k" in c["input"]]
            calls = [self._call("find_similar_days", {"date": d, "k": 29}) for d in days]
            return self._turn(calls, 0.0)
        for call in turn.tool_calls:
            call["input"].update(WIDE.get(call["name"], {}))
        return turn


def _results(message):
    """Each tool result of a message, parsed."""
    return [json.loads(b["content"]) for b in message["content"]]


@pytest.mark.parametrize("engine", [raw_loop, graph], ids=["raw", "graph"])
def test_a_long_five_day_run_is_trimmed_at_the_default_cap(engine, store, tmp_path, monkeypatch):
    monkeypatch.delenv("AGENT_MAX_CONTEXT_CHARS", raising=False)
    cap = guards.Limits().context_cap_chars
    assert guards.read_limits().context_cap_chars == cap == 60_000
    model, events = _Wide(), []
    result = engine.run(
        FIVE_DAYS, test_parity.AS_OF, model, store, runs_dir=tmp_path, on_event=events.append
    )

    # The run still answers, for all five days.
    assert (result.ended_by, result.error) == ("answer", None)
    assert result.answer["status"] == "ok" and len(result.answer["days"]) == 5
    assert result.totals["tool_calls"] == 20

    # Only the last call was over the cap, and it was trimmed.
    calls = [e for e in events if e["event"] == "model_call"]
    trimmed = [e["trimmed_chars"] for e in calls]
    assert trimmed[:3] == [0, 0, 0] and trimmed[3] > 0
    assert calls[3]["context_chars"] + trimmed[3] > cap  # the full conversation

    # The older similar-day results lost their rows; the latest kept all 29.
    seen = model.seen
    older = [r for r in _results(seen[4]) if "similar_days" in r or "trimmed" in r]
    assert len(older) == 5
    assert all(r["trimmed"] == context.TRIMMED_NOTE for r in older)
    assert all(len(r["similar_days"]) == context.KEEP_DATES for r in older)
    latest = _results(seen[-1])
    assert [len(r["similar_days"]) for r in latest] == [29] * 5
    assert not any("trimmed" in r for r in latest)
    assert latest == [e["result"] for e in events if e["event"] == "tool_call"][-5:]
    assert calls[3]["context_chars"] == context.size(system_prompt(test_parity.AS_OF), seen)

    # The trace file records the same trimmed_chars.
    (path,) = tmp_path.glob("*.jsonl")
    assert str(path) == str(result.trace_path)
    lines = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    assert [e["trimmed_chars"] for e in lines if e["event"] == "model_call"] == trimmed
