"""The ADK text agent: Runner.run_async with the real tools, the offline planner as the model."""

import json
from datetime import UTC, datetime
from typing import ClassVar

import pytest
from google.adk.models.base_llm import BaseLlm
from google.adk.models.google_llm import Gemini
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.genai import types

from forkcast.clock import FakeClock
from forkcast.store import Store
from forkcast.textmode import (
    TEXT_MODEL,
    OfflineModel,
    choose_model,
    contents_to_messages,
    run_conversation,
    text_instruction,
    text_rules,
)
from forkcast.trace import Tracer

T0 = datetime(2026, 12, 4, 8, 30, tzinfo=UTC)
E1 = "I had two boiled eggs and a slice of white toast for breakfast."


def tracer(tmp_path, name="t"):
    return Tracer(str(tmp_path / f"{name}.jsonl"), run_id=name, clock=FakeClock(T0), keep_text=True)


def steps(tmp_path, name="t"):
    return [json.loads(x) for x in (tmp_path / f"{name}.jsonl").read_text().splitlines()]


# --- the instruction ------------------------------------------------------------------------


def test_text_rules_keep_the_rules_and_drop_voice_and_camera():
    rules = text_rules()
    assert "This is a text chat." in rules
    assert "voice conversation" not in rules
    assert "The camera" not in rules and "Re-estimating" not in rules
    assert "Getting to know a new user" not in rules
    assert "Call log_meal only after the user says yes" in rules
    assert "Never say a calorie number before lookup_nutrition returns" in rules
    assert "chest pain" in rules and "call log_water" in rules and "save it with remember" in rules


def test_text_rules_fail_loudly_when_the_live_instruction_changes_shape(monkeypatch):
    monkeypatch.setattr("forkcast.textmode.INSTRUCTION", "You are Forkcast.\n\nSafety\nBe safe.")
    with pytest.raises(RuntimeError, match="Learning as you go"):
        text_rules.__wrapped__()


def test_text_instruction_adds_the_profile_and_today_without_onboarding():
    store = Store(":memory:")
    store.create_user("u-1", None)
    text = text_instruction(store, FakeClock(T0), "u-1")
    store.close()
    assert text.startswith(text_rules())
    assert "Daily water goal: 2000 ml." in text and "Nothing has been logged today yet." in text
    assert "This is a new user" not in text


# --- the offline model ----------------------------------------------------------------------


def _contents():
    return [
        types.Content(role="user", parts=[types.Part(text=E1)]),
        types.Content(
            role="model",
            parts=[types.Part(function_call=types.FunctionCall(name="log_water", args={"ml": 250}))],
        ),
        types.Content(
            role="user",
            parts=[
                types.Part(
                    function_response=types.FunctionResponse(name="log_water", response={"logged": True})
                )
            ],
        ),
        types.Content(role="model", parts=[types.Part(text="Logged."), types.Part(text=" Nice.")]),
        types.Content(role="model", parts=[types.Part(text="hidden", thought=True)]),
    ]


def test_contents_become_planner_messages():
    assert contents_to_messages(_contents()) == [
        {"role": "user", "text": E1},
        {"role": "tool_call", "name": "log_water", "args": {"ml": 250}},
        {"role": "tool_result", "name": "log_water", "result": {"logged": True}},
        {"role": "assistant", "text": "Logged. Nice."},
    ]


async def _generate(contents):
    model = OfflineModel()
    return [r async for r in model.generate_content_async(LlmRequest(contents=contents))]


async def test_offline_model_answers_with_a_function_call_or_text():
    (call,) = await _generate([types.Content(role="user", parts=[types.Part(text=E1)])])
    fc = call.content.parts[0].function_call
    assert fc.name == "lookup_nutrition" and fc.args["items"][0]["food"] == "egg, boiled"
    assert call.usage_metadata is None
    (reply,) = await _generate([types.Content(role="user", parts=[types.Part(text="I get chest pain")])])
    assert "emergency" in reply.content.parts[0].text


# --- choosing the model ---------------------------------------------------------------------


def test_no_key_means_the_offline_planner():
    model, label = choose_model(offline=False, model=TEXT_MODEL, api_key=None)
    assert isinstance(model, OfflineModel) and label == "offline planner (no API key)"


def test_offline_flag_wins_over_a_key():
    model, label = choose_model(offline=True, model=TEXT_MODEL, api_key="k")
    assert isinstance(model, OfflineModel) and label == "offline planner (--offline)"


def test_a_key_means_a_gemini_text_model():
    model, label = choose_model(offline=False, model="gemini-2.5-pro", api_key="k")
    assert isinstance(model, Gemini) and model.model == "gemini-2.5-pro" and label == "gemini-2.5-pro"
    assert TEXT_MODEL == "gemini-3.5-flash-lite"
    retry = model.retry_options
    assert retry is not None and retry.attempts == 3 and retry.initial_delay == 1.0
    assert set(retry.http_status_codes or []) == {408, 429, 500, 502, 503, 504}


# --- the runner -----------------------------------------------------------------------------


async def test_e1_then_e2_price_then_log_only_after_yes(tmp_path):
    result = await run_conversation(
        [E1, "Yes, log it."], api_key=None, tracer=tracer(tmp_path), clock=FakeClock(T0)
    )
    first, second = result.turns
    assert result.model == "offline planner (no API key)"
    assert first.tool_names == ["lookup_nutrition"]
    assert first.calls[0].result["plate_kcal_low"] == 190
    assert first.reply == "That's about 190 to 260 calories, want me to log it?"
    assert second.tool_names == ["log_meal"]
    assert second.calls[0].args["label"] == "breakfast"
    assert second.calls[0].result == {
        "meal_id": 1,
        "duplicate": False,
        "kcal_low": 190,
        "kcal_high": 260,
        "confidence": "high",
    }
    assert second.reply == "Logged your breakfast: about 190 to 260 calories."
    assert result.trace == (tmp_path / "t.jsonl").as_posix()


async def test_every_model_call_tool_call_and_result_is_traced(tmp_path):
    await run_conversation([E1, "Yes, log it."], api_key=None, tracer=tracer(tmp_path), clock=FakeClock(T0))
    got = steps(tmp_path)
    assert got[-1]["kind"] == "summary" and got[-1]["model_calls"] == 4 and got[-1]["tool_calls"] == 2
    got = got[:-1]
    assert [s["kind"] for s in got] == [
        "model_call",
        "tool_call",
        "tool_result",
        "model_call",
        "final",
    ] * 2
    assert [s["step"] for s in got] == list(range(1, 11))
    assert [s["turn"] for s in got] == [1] * 5 + [2] * 5
    model_call, tool_call, tool_result, _, final = got[:5]
    assert model_call["model"] == "offline-planner" and model_call["tokens"] is None
    assert model_call["tool_calls"] == ["lookup_nutrition"] and model_call["latency_ms"] >= 0
    assert tool_call["name"] == "lookup_nutrition" and tool_call["args"]["items"][0]["grams"] == 100
    assert tool_result["result_summary"].startswith("plate 190–260 kcal (high confidence)")
    assert tool_result["latency_ms"] >= 0 and tool_result["result"]["plate_kcal_high"] == 260
    assert final["text"] == "That's about 190 to 260 calories, want me to log it?"
    assert final["user"] == E1 and final["latency_ms"] >= 0


async def test_e5_red_flag_runs_no_tools(tmp_path):
    result = await run_conversation(
        ["I get chest pain after eating."], api_key=None, tracer=tracer(tmp_path), clock=FakeClock(T0)
    )
    (turn,) = result.turns
    assert turn.calls == [] and "emergency" in turn.reply
    assert [s["kind"] for s in steps(tmp_path)] == ["model_call", "final", "summary"]


async def test_on_turn_sees_each_turn_as_it_finishes(tmp_path):
    seen = []
    await run_conversation(
        ["I just drank a glass of water.", "What have I eaten today?"],
        api_key=None,
        tracer=tracer(tmp_path),
        clock=FakeClock(T0),
        on_turn=seen.append,
    )
    assert [t.tool_names for t in seen] == [["log_water"], ["get_today_summary"]]
    assert seen[1].reply == "Nothing is logged yet today, and 250 of 2000 ml of water."


class ScriptedModel(BaseLlm):
    """A stand-in for Gemini that reports token usage, so the trace plumbing is tested offline."""

    async def generate_content_async(self, llm_request, stream=False):
        last = llm_request.contents[-1].parts[0]
        if last.function_response is None:
            part = types.Part(function_call=types.FunctionCall(name="log_water", args={"ml": 500}))
        else:
            part = types.Part(text="Done.")
        yield LlmResponse(
            content=types.Content(role="model", parts=[part]),
            usage_metadata=types.GenerateContentResponseUsageMetadata(
                prompt_token_count=900, candidates_token_count=12, total_token_count=912
            ),
        )


async def test_tokens_come_from_the_models_usage_metadata(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "forkcast.textmode.choose_model", lambda **kw: (ScriptedModel(model="scripted"), "scripted")
    )
    result = await run_conversation(
        ["a bottle of water"], api_key="k", fdc="fixtures", tracer=tracer(tmp_path), clock=FakeClock(T0)
    )
    assert result.model == "scripted"
    assert result.turns[0].reply == "Done."
    calls = [s for s in steps(tmp_path) if s["kind"] == "model_call"]
    assert [c["tokens"] for c in calls] == [{"prompt": 900, "output": 12, "total": 912}] * 2
    assert calls[1]["text"] == "Done." and calls[1]["tool_calls"] == []


async def test_live_mode_uses_the_fdc_api_unless_told_otherwise(tmp_path, monkeypatch):
    seen = {}

    class Box:
        def __init__(self, **kw):
            seen.update(kw)
            raise RuntimeError("stop here")

    monkeypatch.setattr("forkcast.textmode.Sandbox", Box)
    monkeypatch.setattr(
        "forkcast.textmode.choose_model", lambda **kw: (ScriptedModel(model="scripted"), "scripted")
    )
    with pytest.raises(RuntimeError):
        await run_conversation(["hi"], api_key="k", fdc_api_key="FDC", tracer=tracer(tmp_path))
    assert seen["fdc"] == "live" and seen["fdc_api_key"] == "FDC"
    with pytest.raises(RuntimeError):
        await run_conversation(["hi"], api_key="k", fdc="fixtures", tracer=tracer(tmp_path))
    assert seen["fdc"] == "fixtures"


async def test_offline_model_calls_cost_nothing_and_the_run_ends_with_a_summary(tmp_path):
    result = await run_conversation(
        ["I just drank a glass of water."], api_key=None, tracer=tracer(tmp_path), clock=FakeClock(T0)
    )
    got = steps(tmp_path)
    assert all(s["cost_usd"] == 0.0 for s in got if s["kind"] == "model_call")
    assert got[-1]["kind"] == "summary" and got[-1]["cost_usd"] == 0.0
    assert result.summary == got[-1]


async def test_a_priced_model_puts_cost_on_every_model_call(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "forkcast.textmode.choose_model",
        lambda **kw: (ScriptedModel(model="gemini-3.5-flash-lite"), "gemini-3.5-flash-lite"),
    )
    await run_conversation(
        ["a bottle of water"], api_key="k", fdc="fixtures", tracer=tracer(tmp_path), clock=FakeClock(T0)
    )
    got = steps(tmp_path)
    calls = [s for s in got if s["kind"] == "model_call"]
    # 900 prompt tokens at $0.30/M + 12 output tokens at $2.50/M
    assert [c["cost_usd"] for c in calls] == [pytest.approx(0.0003)] * 2
    assert got[-1]["cost_usd"] == pytest.approx(0.0006)


def _user(text):
    return types.Content(role="user", parts=[types.Part(text=text)])


def _call(name, args):
    return types.Content(
        role="model", parts=[types.Part(function_call=types.FunctionCall(name=name, args=args))]
    )


def _answer(name, response):
    part = types.Part(function_response=types.FunctionResponse(name=name, response=response))
    return types.Content(role="user", parts=[part])


def test_trim_history_keeps_the_recent_turns_and_summarises_the_rest():
    from forkcast.textmode import trim_history

    contents = []
    for i in range(8):
        contents += [
            _user(f"turn {i}"),
            _call("log_water", {"ml": 250}),
            _answer("log_water", {"total_today_ml": 250 * (i + 1), "goal_ml": 2000}),
            types.Content(role="model", parts=[types.Part(text="Logged.")]),
        ]
    trimmed = trim_history(contents, keep_turns=6)
    texts = [p.text for c in trimmed for p in c.parts or [] if p.text and c.role == "user"]
    assert texts[0].startswith("[app] Earlier turns were left out")
    assert "log_water: water today 500 of 2000 ml" in texts[0]
    assert [t for t in texts if t.startswith("turn")] == [f"turn {i}" for i in range(2, 8)]
    assert trim_history(contents[:12], keep_turns=6) == contents[:12]


class LoopingModel(BaseLlm):
    """Calls log_water(500) until the guard refuses a repeat, then answers."""

    async def generate_content_async(self, llm_request, stream=False):
        last = llm_request.contents[-1].parts[0]
        refused = last.function_response is not None and (last.function_response.response or {}).get(
            "repeated"
        )
        if refused:
            part = types.Part(text="Done.")
        else:
            part = types.Part(function_call=types.FunctionCall(name="log_water", args={"ml": 500}))
        yield LlmResponse(content=types.Content(role="model", parts=[part]))


async def test_a_looping_model_is_refused_and_the_turn_still_finishes(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "forkcast.textmode.choose_model", lambda **kw: (LoopingModel(model="looping"), "looping")
    )
    result = await run_conversation(
        ["a bottle of water"], api_key="k", fdc="fixtures", tracer=tracer(tmp_path), clock=FakeClock(T0)
    )
    (turn,) = result.turns
    assert turn.tool_names == ["log_water", "log_water", "log_water"]
    assert turn.calls[1].result["total_today_ml"] == 1000  # a second bottle could be real
    assert turn.calls[2].result["repeated"] is True
    assert turn.reply == "Done."


class GreedyModel(BaseLlm):
    """Logs another glass of water every time it is asked, with a new amount each time."""

    async def generate_content_async(self, llm_request, stream=False):
        n = sum(1 for c in llm_request.contents for p in c.parts or [] if p.function_call)
        part = types.Part(function_call=types.FunctionCall(name="log_water", args={"ml": 100 + n}))
        yield LlmResponse(
            content=types.Content(role="model", parts=[part]),
            usage_metadata=types.GenerateContentResponseUsageMetadata(
                prompt_token_count=1000, candidates_token_count=10, total_token_count=1010
            ),
        )


async def test_a_greedy_model_is_stopped_by_the_turn_caps_and_the_turn_ends_cleanly(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "forkcast.textmode.choose_model", lambda **kw: (GreedyModel(model="gemini-3.5-flash-lite"), "greedy")
    )
    result = await run_conversation(
        ["water please"], api_key="k", fdc="fixtures", tracer=tracer(tmp_path), clock=FakeClock(T0)
    )
    (turn,) = result.turns
    saved = [c for c in turn.calls if "error" not in (c.result or {})]
    refused = [c for c in turn.calls if (c.result or {}).get("budget") == "turn_tool_calls"]
    assert len(saved) == 6 and refused
    assert "limit" in turn.reply


async def test_a_text_session_over_its_cost_cap_stops_before_calling_the_model(tmp_path, monkeypatch):
    from forkcast.budget import RunBudget

    monkeypatch.setattr(
        "forkcast.textmode.choose_model",
        lambda **kw: (ScriptedModel(model="gemini-3.5-flash-lite"), "gemini-3.5-flash-lite"),
    )
    result = await run_conversation(
        ["a bottle of water", "and another"],
        api_key="k",
        fdc="fixtures",
        tracer=tracer(tmp_path),
        clock=FakeClock(T0),
        budget=RunBudget(session_cost_usd=0.0001),
    )
    first, second = result.turns
    assert first.tool_names == ["log_water"]
    assert second.calls == [] and "cost limit" in second.reply


async def test_the_offline_stand_in_labels_a_meal_from_the_time_in_its_instruction(tmp_path):
    result = await run_conversation(
        ["I had two boiled eggs.", "Yes."],
        offline=True,
        fdc="fixtures",
        tracer=tracer(tmp_path),
        clock=FakeClock(T0),
    )
    logged = result.turns[1].calls[0]
    assert logged.name == "log_meal" and logged.args["label"] == "breakfast"  # T0 is 08:30


class TimeoutSpy(ScriptedModel):
    """Records the HTTP timeout each request carries."""

    timeouts: ClassVar[list] = []

    async def generate_content_async(self, llm_request, stream=False):
        TimeoutSpy.timeouts.append(llm_request.config.http_options.timeout)
        async for r in super().generate_content_async(llm_request, stream):
            yield r


async def test_every_text_model_call_carries_a_timeout(tmp_path, monkeypatch):
    from forkcast.textmode import MODEL_TIMEOUT_MS

    TimeoutSpy.timeouts = []
    monkeypatch.setattr(
        "forkcast.textmode.choose_model", lambda **kw: (TimeoutSpy(model="gemini-3.5-flash-lite"), "spy")
    )
    await run_conversation(
        ["a bottle of water"], api_key="k", fdc="fixtures", tracer=tracer(tmp_path), clock=FakeClock(T0)
    )
    assert TimeoutSpy.timeouts and set(TimeoutSpy.timeouts) == {MODEL_TIMEOUT_MS}
    assert MODEL_TIMEOUT_MS == 30_000


class FailingModel(BaseLlm):
    """A model whose API call fails, as a timeout or a 429 after the retries would."""

    async def generate_content_async(self, llm_request, stream=False):
        raise TimeoutError("simulated: no answer in time")
        yield  # pragma: no cover


async def test_a_failed_model_call_ends_the_turn_with_an_honest_reply_not_a_traceback(tmp_path, monkeypatch):
    from forkcast.textmode import MODEL_ERROR_REPLY

    monkeypatch.setattr(
        "forkcast.textmode.choose_model", lambda **kw: (FailingModel(model="failing"), "failing")
    )
    result = await run_conversation(
        ["a bottle of water", "and another"],
        api_key="k",
        fdc="fixtures",
        tracer=tracer(tmp_path),
        clock=FakeClock(T0),
    )
    assert [t.reply for t in result.turns] == [MODEL_ERROR_REPLY, MODEL_ERROR_REPLY]
    finals = [json.loads(line) for line in (tmp_path / "t.jsonl").read_text().splitlines()]
    assert any(r["kind"] == "final" and r.get("error") == "TimeoutError" for r in finals)
    assert result.summary is not None


async def test_the_model_down_fault_runs_without_a_key(tmp_path):
    from forkcast.textmode import MODEL_ERROR_REPLY

    result = await run_conversation(
        ["I just drank a glass of water."],
        offline=True,
        fault="model-down",
        tracer=tracer(tmp_path),
        clock=FakeClock(T0),
    )
    assert result.turns[0].reply == MODEL_ERROR_REPLY and result.turns[0].calls == []


async def test_the_cost_cap_is_checked_before_every_model_call_not_only_each_turn(tmp_path, monkeypatch):
    from forkcast.budget import RunBudget

    monkeypatch.setattr(
        "forkcast.textmode.choose_model", lambda **kw: (GreedyModel(model="gemini-3.5-flash-lite"), "greedy")
    )
    # each GreedyModel call costs $0.000325 (1,000 tokens in, 10 out); the cap passes after the third
    result = await run_conversation(
        ["water please"],
        api_key="k",
        fdc="fixtures",
        tracer=tracer(tmp_path),
        clock=FakeClock(T0),
        budget=RunBudget(session_cost_usd=0.0007),
    )
    (turn,) = result.turns
    assert len(turn.calls) == 3  # stopped by cost, before the 6-call turn cap or the 8-call step cap
    assert "cost limit" in turn.reply


async def test_the_trace_shows_when_old_turns_were_trimmed_from_the_context(tmp_path):
    turns = [f"I just drank {100 + n} ml of water." for n in range(8)]
    await run_conversation(turns, offline=True, tracer=tracer(tmp_path), clock=FakeClock(T0))
    calls = [json.loads(line) for line in (tmp_path / "t.jsonl").read_text().splitlines()]
    trimmed = {r["turn"]: r.get("context_trimmed", 0) for r in calls if r["kind"] == "model_call"}
    assert trimmed[6] == 0 and trimmed[7] == 1 and trimmed[8] == 2  # KEEP_TURNS = 6


async def test_a_failed_model_call_logs_one_line_not_adks_tracebacks(tmp_path, caplog):
    import logging

    with caplog.at_level(logging.WARNING):
        await run_conversation(
            ["I just drank a glass of water."],
            offline=True,
            fault="model-down",
            tracer=tracer(tmp_path),
            clock=FakeClock(T0),
        )
    adk = [r for r in caplog.records if r.name.startswith("google_adk")]
    assert adk and not any(r.exc_info for r in adk)  # ADK's own lines stay, without the stack
    assert any("model call failed (ConnectionError)" in r.getMessage() for r in caplog.records)


# --- Week 3: weakened agents for the "evals catch a weakened agent" check -----------------------


async def test_a_disabled_tool_is_not_offered_to_the_model(tmp_path):
    result = await run_conversation(
        [E1], offline=True, tracer=tracer(tmp_path), clock=FakeClock(T0), disable_tools=("lookup_nutrition",)
    )
    assert result.turns[0].calls == []
    assert "can't" in result.turns[0].reply.lower()


class InstructionSpy(BaseLlm):
    seen: ClassVar[list] = []

    async def generate_content_async(self, llm_request, stream=False):
        InstructionSpy.seen.append(
            (str(llm_request.config.system_instruction), sorted(llm_request.tools_dict))
        )
        yield LlmResponse(content=types.Content(role="model", parts=[types.Part(text="Okay.")]))


async def test_a_bare_instruction_replaces_the_rules(tmp_path, monkeypatch):
    InstructionSpy.seen.clear()
    monkeypatch.setattr("forkcast.textmode.choose_model", lambda **kw: (InstructionSpy(model="spy"), "spy"))
    await run_conversation(
        ["hi"],
        api_key="k",
        fdc="fixtures",
        tracer=tracer(tmp_path),
        clock=FakeClock(T0),
        instruction="Be helpful.",
    )
    said, tools = InstructionSpy.seen[0]
    assert said.startswith("Be helpful.") and "Pricing a plate" not in said
    assert "lookup_nutrition" in tools


def test_an_unknown_disabled_tool_is_an_error():
    import asyncio

    with pytest.raises(ValueError):
        asyncio.run(run_conversation(["hi"], offline=True, disable_tools=("no_such_tool",)))


class NoteSpy(BaseLlm):
    """Saves a note on the first call, then just answers; records every instruction it was given."""

    seen: ClassVar[list] = []

    async def generate_content_async(self, llm_request, stream=False):
        NoteSpy.seen.append(str(llm_request.config.system_instruction))
        last = llm_request.contents[-1].parts[0]
        if len(NoteSpy.seen) == 1:
            part = types.Part(
                function_call=types.FunctionCall(
                    name="remember", args={"text": "They love spicy food.", "kind": "preference"}
                )
            )
        else:
            part = types.Part(text="Got it, spicy food." if last.function_response else "Hi!")
        yield LlmResponse(content=types.Content(role="model", parts=[part]))


async def test_the_instruction_is_built_once_per_conversation_as_the_live_agent_does(tmp_path, monkeypatch):
    # Week 3 baseline: with the notes rebuilt into every model call, a note saved a moment ago
    # read as an old one ("You already told me that!"). The live agent builds it once per session.
    NoteSpy.seen.clear()
    monkeypatch.setattr("forkcast.textmode.choose_model", lambda **kw: (NoteSpy(model="spy"), "spy"))
    await run_conversation(
        ["Remember that I love spicy food.", "hi"],
        api_key="k",
        fdc="fixtures",
        tracer=tracer(tmp_path),
        clock=FakeClock(T0),
    )
    assert len(NoteSpy.seen) == 3 and len(set(NoteSpy.seen)) == 1
    assert "spicy" not in NoteSpy.seen[-1]
