"""Trimming older similar-day rows from the copy sent to the model."""

from __future__ import annotations

import copy
import datetime as dt
import json
import time

import pytest

from agent import context, core, graph, raw_loop
from agent.llm import ModelTurn, ScriptedModel
from agent.output import extract_json, validate
from agent.prompts import system_prompt
from agent.trace import Tracer
from tests import test_parity
from tests.test_loop_guard import FIVE_DAYS

store = test_parity.store  # one shared file store, as in test_parity
SYSTEM = system_prompt(test_parity.AS_OF)


class _OneMore(ScriptedModel):
    """Scripted model that asks one more call before it answers.

    The similar-day results are then no longer the latest turn, so
    they can be trimmed. `seen` is the conversation of the last call.
    """

    def respond(self, system, messages, tools):
        """Answer as the scripted model, after one extra call."""
        self.seen = messages
        turn = super().respond(system, messages, tools)
        if turn.stop_reason == "end_turn" and len(messages) == 5:
            call = self._call("get_past_errors", {"lead_days": 1, "window_days": 14})
            return self._turn([call], time.perf_counter())
        return turn


@pytest.fixture(scope="module")
def five_days(store):
    """The a03-style conversation as the model gets it before answering."""
    model = _OneMore()
    assert raw_loop.run(FIVE_DAYS, test_parity.AS_OF, model, store, runs_dir=None).ended_by == (
        "answer"
    )
    return model.seen


def _results(message):
    """Each tool result of a message, parsed, by its tool_use id."""
    return {b["tool_use_id"]: json.loads(b["content"]) for b in message["content"]}


def test_under_the_cap_the_conversation_is_sent_as_it_is(five_days):
    sent, chars, trimmed = context.trim(SYSTEM, five_days, 60_000)
    assert (sent, trimmed) == (five_days, 0) and sent is five_days
    assert chars == len(SYSTEM) + len(json.dumps(five_days)) < 60_000


def test_over_the_cap_older_similar_day_rows_are_trimmed(five_days, caplog):
    before = copy.deepcopy(five_days)
    sent, chars, trimmed = context.trim(SYSTEM, five_days, 10_000)
    assert caplog.records[-1].levelname == "WARNING"  # 17,790 sent is still over 10,000
    assert five_days == before  # the run's own history is not changed
    assert chars == context.size(SYSTEM, sent) and trimmed == context.size(SYSTEM, before) - chars
    assert sent[-1] is five_days[-1]  # the latest turn is never trimmed
    assert sent[:4] == before[:4]  # question, forecasts and the calls asked for
    names = {b["id"]: b["name"] for b in before[3]["content"]}
    full, cut = _results(before[4]), _results(sent[4])
    assert [names[i] for i in cut if cut[i] != full[i]] == ["find_similar_days"] * 5
    for use_id, result in cut.items():
        if names[use_id] == "find_similar_days":
            rows = full[use_id].pop("similar_days")
            assert result.pop("similar_days") == [{"date": r["date"]} for r in rows[:5]]
            assert result.pop("trimmed") == context.TRIMMED_NOTE
            assert result == full[use_id]  # summary and rain_days_among_similar kept


def test_the_scripted_answer_from_the_trimmed_copy_is_the_same(five_days):
    sent, _, trimmed = context.trim(SYSTEM, five_days, 10_000)
    assert trimmed > 0
    full, cut = (ScriptedModel().respond(SYSTEM, m, []).text for m in (five_days, sent))
    answer = validate(extract_json(cut))
    assert answer["status"] == "ok" and len(answer["days"]) == 5
    assert answer == validate(extract_json(full))


def test_error_results_and_other_tools_are_left_alone():
    def turn(use_id, name, result, is_error=False):
        use = {"type": "tool_use", "id": use_id, "name": name, "input": {}}
        block = {"type": "tool_result", "tool_use_id": use_id, "is_error": is_error}
        block["content"] = json.dumps(result)
        return [{"role": "assistant", "content": [use]}, {"role": "user", "content": [block]}]

    messages = [{"role": "user", "content": "q"}]
    messages += turn("a", "find_similar_days", {"error": "x" * 500}, is_error=True)
    messages += turn("b", "get_past_errors", {"similar_days": [{"date": "d"}] * 9})
    messages += turn("c", "get_forecast", {"date": "d"})
    assert context.trim("s", messages, 10) == (messages, context.size("s", messages), 0)


def test_the_model_call_event_records_trimmed_chars():
    tracer = Tracer("raw", "scripted", dt.date(2026, 11, 18), runs_dir=None)
    tracer.model_call(1, ModelTurn([], [], "tool_use", "scripted"), 9_000, trimmed_chars=1_234)
    tracer.model_call(2, ModelTurn([], [], "end_turn", "scripted"), 2_000)
    assert [e["trimmed_chars"] for e in tracer.events[-2:]] == [1_234, 0]


def _both_engines(store):
    """Run _OneMore on the five-day question through test_parity._run.

    The two engines must agree, down to each model call's
    trimmed_chars. Returns that run and the conversation each model
    saw last.
    """
    models = []

    def make_model():
        models.append(_OneMore())
        return models[-1]

    case = (None, None, make_model, FIVE_DAYS, None)
    raw, grp = (test_parity._run(e, case, store, trimmed=True) for e in (raw_loop, graph))
    assert raw == grp
    return raw, [m.seen for m in models]


def test_at_the_default_cap_a_five_day_run_trims_nothing(store):
    (_, error, ended_by, sequence, counts, trimmed), _ = _both_engines(store)
    assert (error, ended_by, len(sequence)) == (None, "answer", 16)
    assert counts == {"model_calls": 4, "tool_calls": 16}
    assert trimmed == [0, 0, 0, 0]


def test_at_a_cap_of_10000_both_engines_trim_and_still_answer(five_days, monkeypatch, store):
    full = _both_engines(store)[0]
    monkeypatch.setenv("AGENT_MAX_CONTEXT_CHARS", "10000")
    (answer, *run, trimmed), seen = _both_engines(store)
    assert trimmed[:3] == [0, 0, 0] and trimmed[-1] > 0
    assert validate(answer) == full[0] and answer["status"] == "ok" and len(answer["days"]) == 5
    assert run == list(full[1:5])  # same error, ended_by, tools and counts
    for messages in seen:
        cut = [json.loads(b["content"]) for b in messages[4]["content"]]
        assert sum(r.get("trimmed") == context.TRIMMED_NOTE for r in cut) == 5
        latest = [json.loads(b["content"]) for b in messages[-1]["content"]]
        assert latest == [json.loads(b["content"]) for b in five_days[-1]["content"]]


def test_call_model_sends_the_trimmed_copy_and_keeps_the_full_history(five_days, monkeypatch):
    monkeypatch.setenv("AGENT_MAX_CONTEXT_CHARS", "10000")
    tracer = Tracer("raw", "scripted", test_parity.AS_OF, runs_dir=None)
    state = {**core.initial_state(FIVE_DAYS, SYSTEM), "messages": five_days, "turn": 3}
    before, model = copy.deepcopy(five_days), _OneMore()
    update = core.call_model(state, model, tracer)
    sent, chars, trimmed = context.trim(SYSTEM, before, 10_000)
    assert model.seen == sent != before
    assert state["messages"] == before == update["messages"][:-1]
    assert update["messages"][-1]["role"] == "assistant"
    event = tracer.events[-1]
    assert (event["context_chars"], event["trimmed_chars"]) == (chars, trimmed) and trimmed > 0
