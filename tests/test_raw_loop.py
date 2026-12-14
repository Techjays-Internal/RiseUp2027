"""The hand-written agent loop: model call, tool calls, results back, at most MAX_STEPS, no framework."""

import json
from datetime import UTC, datetime
from types import SimpleNamespace

from forkcast import raw_loop
from forkcast.clock import FakeClock
from forkcast.raw_loop import DECLARATIONS, MAX_STEPS, STEP_LIMIT_REPLY, GeminiModel, PlannerModel, run_loop
from forkcast.sandbox import Sandbox
from forkcast.trace import Tracer

T0 = datetime(2026, 12, 11, 8, 30, tzinfo=UTC)


class Scripted:
    """A model that returns the given steps in order, then the last one forever."""

    name = "scripted"

    def __init__(self, *steps):
        self.steps = list(steps)
        self.seen = []

    def next(self, messages, instruction):
        self.seen.append(list(messages))
        step = self.steps.pop(0) if len(self.steps) > 1 else self.steps[0]
        return step, None


async def run(text, model, tmp_path, **kw):
    tracer = Tracer(str(tmp_path / "trace.jsonl"), clock=FakeClock(T0))
    async with Sandbox(clock=FakeClock(T0)) as box:
        result = await run_loop(text, model=model, box=box, tracer=tracer, **kw)
        water = box.store.today_summary(box.user_id, T0.date())["water_ml"]
    return result, water, tracer


async def test_the_loop_calls_a_tool_feeds_the_result_back_and_answers(tmp_path):
    result, water, _ = await run("I just drank a glass of water.", PlannerModel(), tmp_path)
    assert [c.name for c in result.calls] == ["log_water"]
    assert result.calls[0].result["total_today_ml"] == 250
    assert result.stopped == "answer" and "250" in result.reply
    assert result.steps == 2  # one model call that asked for the tool, one that answered
    assert water == 250


async def test_the_loop_stops_cleanly_at_its_step_cap(tmp_path):
    greedy = Scripted(*[{"tool": "log_water", "args": {"ml": 100 + i}} for i in range(10)])
    result, water, _ = await run("water", greedy, tmp_path, max_steps=3)
    assert result.stopped == "max_steps" and result.reply == STEP_LIMIT_REPLY
    assert len(result.calls) == 3 and water == 100 + 101 + 102
    assert MAX_STEPS == 6


async def test_an_unknown_tool_goes_back_to_the_model_as_an_error(tmp_path):
    model = Scripted({"tool": "delete_everything", "args": {}}, {"text": "Sorry, I can't do that."})
    result, _, _ = await run("wipe it", model, tmp_path)
    assert "unknown tool" in result.calls[0].result["error"]
    assert model.seen[1][-1] == {
        "role": "tool_result",
        "name": "delete_everything",
        "result": result.calls[0].result,
    }
    assert result.reply == "Sorry, I can't do that."


async def test_arguments_are_checked_against_the_declaration_before_the_tool_runs(tmp_path):
    model = Scripted({"tool": "log_water", "args": {"ml": "lots"}}, {"text": "How much was it?"})
    result, water, _ = await run("I drank some water", model, tmp_path)
    assert "ml must be an integer" in result.calls[0].result["error"]
    missing = Scripted({"tool": "log_water", "args": {}}, {"text": "How much?"})
    result2, _, _ = await run("water", missing, tmp_path)
    assert "ml is required" in result2.calls[0].result["error"]
    assert water == 0


async def test_every_step_is_traced_with_latency_and_a_summary(tmp_path, monkeypatch):
    monkeypatch.setenv("FORKCAST_LOG_TRANSCRIPTS", "1")  # this test reads the words back
    await run("I just drank a glass of water.", PlannerModel(), tmp_path)
    records = [json.loads(line) for line in (tmp_path / "trace.jsonl").read_text().splitlines()]
    kinds = [r["kind"] for r in records]
    assert kinds == ["model_call", "tool_call", "tool_result", "model_call", "final", "summary"]
    assert records[-2]["user"] == "I just drank a glass of water."
    assert all(r["latency_ms"] is not None for r in records if r["kind"] in ("model_call", "tool_result"))
    assert (
        records[-1]["model_calls"] == 2 and records[-1]["tool_calls"] == 1 and records[-1]["cost_usd"] == 0.0
    )


def fake_client(*responses):
    sent = []

    def generate_content(*, model, contents, config):
        sent.append({"model": model, "contents": list(contents), "config": config})
        return responses[len(sent) - 1]

    return SimpleNamespace(models=SimpleNamespace(generate_content=generate_content)), sent


def response(part, prompt=900, out=12):
    content = SimpleNamespace(role="model", parts=[part])
    usage = SimpleNamespace(
        prompt_token_count=prompt, candidates_token_count=out, total_token_count=prompt + out
    )
    return SimpleNamespace(candidates=[SimpleNamespace(content=content)], usage_metadata=usage)


def test_gemini_gets_hand_written_declarations_and_its_own_turn_back():
    call = SimpleNamespace(function_call=SimpleNamespace(name="log_water", args={"ml": 250}), text=None)
    text = SimpleNamespace(function_call=None, text="You're at 250 ml.")
    client, sent = fake_client(response(call), response(text))
    model = GeminiModel(api_key="k", client=client)
    step, tokens = model.next([{"role": "user", "text": "a glass of water"}], "rules")
    assert step == {"tool": "log_water", "args": {"ml": 250}}
    assert tokens == {"prompt": 900, "output": 12, "total": 912}
    declared = [d.name for d in sent[0]["config"].tools[0].function_declarations]
    assert declared == [d["name"] for d in DECLARATIONS]
    assert sent[0]["config"].automatic_function_calling.disable is True
    history = [
        {"role": "user", "text": "a glass of water"},
        {"role": "tool_call", "name": "log_water", "args": {"ml": 250}, "raw": model.last_content},
        {"role": "tool_result", "name": "log_water", "result": {"water_ml": 250}},
    ]
    step2, _ = model.next(history, "rules")
    assert step2 == {"text": "You're at 250 ml."}
    # the model's own turn goes back as it came (Gemini 3 checks the thought signature on it)
    assert sent[1]["contents"][1] is history[1]["raw"]
    assert sent[1]["contents"][2].parts[0].function_response.response == {"water_ml": 250}


def test_the_command_runs_with_no_key(capsys, monkeypatch, tmp_path):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setattr(raw_loop, "load_dotenv", lambda *a, **k: None)
    code = raw_loop.main(["--trace", str(tmp_path / "t.jsonl"), "I just drank a glass of water."])
    out = capsys.readouterr().out
    assert code == 0
    assert "offline planner" in out and "log_water(ml=250)" in out and "Run: 2 model calls" in out


async def test_a_failed_model_call_stops_the_loop_with_an_honest_reply(tmp_path):
    class Down:
        name = "down"

        def next(self, messages, instruction):
            raise ConnectionError("simulated: the model API is unreachable")

    result, water, _ = await run("I just drank a glass of water.", Down(), tmp_path)
    assert result.stopped == "model_error" and result.reply == raw_loop.MODEL_ERROR_REPLY and water == 0
    records = [json.loads(line) for line in (tmp_path / "trace.jsonl").read_text().splitlines()]
    assert records[0]["kind"] == "model_call" and records[0]["error"] == "ConnectionError"
