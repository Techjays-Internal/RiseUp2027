"""Offline tests: no database, no network, no Claude calls."""

from __future__ import annotations

import datetime as dt
import json
from types import SimpleNamespace

import pytest

from agent import graph, raw_loop
from agent.llm import AnthropicModel, ScriptedModel
from agent.output import AnswerError, apply_guardrails, extract_json, validate
from agent.store import ACTUAL_LAG_DAYS, FileStore
from agent.tools import TOOL_SCHEMAS, ToolContext, run_tool

AS_OF = dt.date(2026, 11, 18)


@pytest.fixture(scope="module")
def store():
    """One file store shared by the tests in this module."""
    return FileStore()


@pytest.fixture
def ctx(store):
    """A fresh tool context on AS_OF that never fetches the live forecast."""
    return ToolContext(store, AS_OF, allow_live_fetch=False)


def _trace_events(result):
    """The event names of a run's trace file, in order."""
    with open(result.trace_path, encoding="utf-8") as trace:
        return [json.loads(line)["event"] for line in trace]


# ---------------------------------------------------------------- leakage guard


def test_history_hides_actuals_not_yet_known(store):
    history = store.history(1, AS_OF)
    assert history[-1].date == AS_OF - dt.timedelta(days=ACTUAL_LAG_DAYS)
    assert all(r.date <= AS_OF - dt.timedelta(days=ACTUAL_LAG_DAYS) for r in history)


def test_forecast_not_issued_yet_is_hidden(store):
    day = AS_OF + dt.timedelta(days=3)
    assert store.forecast(day, 3, AS_OF) is not None  # issued on AS_OF
    assert store.forecast(day, 2, AS_OF) is None  # would be issued tomorrow


def test_similar_days_only_from_known_outcomes(ctx):
    result, is_error, _ = run_tool(ctx, "find_similar_days", {"date": "2026-11-20", "k": 10})
    assert not is_error
    cutoff = AS_OF - dt.timedelta(days=ACTUAL_LAG_DAYS)
    assert all(dt.date.fromisoformat(d["date"]) <= cutoff for d in result["similar_days"])


def test_track_record_is_reported(ctx):
    result, is_error, _ = run_tool(ctx, "get_past_errors", {"lead_days": 2, "window_days": 30})
    assert not is_error
    assert {"tmax", "tmin", "precip"} <= set(result["track_record"])


# ---------------------------------------------------------------- tool refusals


@pytest.mark.parametrize(
    "args, fragment",
    [
        ({"location": "Mumbai", "date": "2026-11-19"}, "not supported"),
        ({"location": "Chennai", "date": "2026-11-27"}, "days ahead"),
        ({"location": "Chennai", "date": "2026-11-10"}, "not in the future"),
        ({"location": "Chennai", "date": "20/11/2026"}, "YYYY-MM-DD"),
    ],
)
def test_get_forecast_refuses(ctx, args, fragment):
    result, is_error, _ = run_tool(ctx, "get_forecast", args)
    assert is_error and fragment in result["error"]


def test_unknown_tool_and_bad_args(ctx):
    assert run_tool(ctx, "delete_everything", {})[1]
    assert run_tool(ctx, "get_past_errors", {"lead": 1})[1]


def test_schemas_are_strict():
    for schema in TOOL_SCHEMAS:
        assert schema["strict"] is True
        params = schema["input_schema"]
        assert params["additionalProperties"] is False
        assert set(params["required"]) == set(params["properties"])


# ---------------------------------------------------------------- output + guardrails


def _answer(**over):
    """A valid "ok" answer, with any top-level keys replaced by `over`."""
    base = {
        "status": "ok",
        "date": "2026-11-20",
        "raw": {"tmax_c": 31.7, "tmin_c": 22.0, "precip_mm": 0.0},
        "corrected": {"tmax_c": 31.5, "tmin_c": 22.6, "precip_mm": 0.0},
        "confidence": "medium",
        "reasons": ["tmin ran cool"],
    }
    base.update(over)
    return base


TOOL_FC = {
    "date": "2026-11-20",
    "lead_days": 2,
    "forecast": {"tmax_c": 31.7, "tmin_c": 22.0, "precip_mm": 0.0},
}


def test_extract_json_from_fenced_text():
    assert (
        extract_json('Here:\n```json\n{"status": "unsupported", "reason": "x"}\n```')["status"]
        == "unsupported"
    )


@pytest.mark.parametrize("text", ["no json here", "{not json}", '{"status": "maybe"}'])
def test_bad_answers_raise(text):
    with pytest.raises(AnswerError):
        validate(extract_json(text))


def test_guardrail_clamps_big_shift_and_negative_rain():
    answer, notes = apply_guardrails(
        _answer(corrected={"tmax_c": 40.0, "tmin_c": 22.0, "precip_mm": -2.0}), TOOL_FC
    )
    assert answer["corrected"]["tmax_c"] == 34.7
    assert answer["corrected"]["precip_mm"] == 0.0
    assert len(notes) == 2


def test_guardrail_uses_tool_raw_not_model_raw():
    answer, notes = apply_guardrails(
        _answer(raw={"tmax_c": 35.0, "tmin_c": 22.0, "precip_mm": 0.0}), TOOL_FC
    )
    assert answer["raw"]["tmax_c"] == 31.7 and notes


def test_guardrail_rejects_answer_without_forecast():
    answer, _ = apply_guardrails(_answer(), None)
    assert answer["status"] == "unsupported"


# ---------------------------------------------------------------- engines


@pytest.mark.parametrize("engine", [raw_loop, graph])
def test_engine_end_to_end(store, engine, tmp_path):
    result = engine.run(
        "What will the weather be in Chennai on 2026-11-20?",
        AS_OF,
        ScriptedModel(),
        store=store,
        runs_dir=tmp_path,
    )
    assert result.answer["status"] == "ok"
    assert result.tool_sequence == ["get_forecast", "get_past_errors", "find_similar_days"]
    events = _trace_events(result)
    assert events[0] == "run_start" and events[-1] == "run_end"
    assert events.count("model_call") == 3 and events.count("tool_call") == 3


def test_engines_agree(store, tmp_path):
    q = "Rain and temperature for Chennai on 2026-11-28?"
    as_of = dt.date(2026, 11, 25)
    a = raw_loop.run(q, as_of, ScriptedModel(), store=store, runs_dir=tmp_path).answer
    b = graph.run(q, as_of, ScriptedModel(), store=store, runs_dir=tmp_path).answer
    assert a == b


class _BadThenGood:
    """Fake model: first final answer is not JSON, second is fine. Checks the repair turn."""

    name = "fake"

    def __init__(self):
        self.inner, self.finals = ScriptedModel(), 0

    def respond(self, system, messages, tools):
        """Pass the scripted turn through, but spoil the first final answer."""
        turn = self.inner.respond(system, messages, tools)
        if turn.stop_reason == "end_turn":
            self.finals += 1
            if self.finals == 1:
                turn.blocks = turn.raw_content = [
                    {"type": "text", "text": "The corrected max is about 31 C."}
                ]
        return turn


@pytest.mark.parametrize("engine", [raw_loop, graph])
def test_repair_turn(store, engine, tmp_path):
    result = engine.run(
        "Weather in Chennai on 2026-11-20?", AS_OF, _BadThenGood(), store=store, runs_dir=tmp_path
    )
    assert result.answer["status"] == "ok"
    events = _trace_events(result)
    assert events.count("repair") == 1


# ------------------------------------------------ Claude adapter (fake client, no call)


def test_anthropic_adapter_request_and_normalisation():
    captured = {}

    def create(**kwargs):
        """Fake messages.create: record the request, return one tool-use turn."""
        captured.update(kwargs)
        return SimpleNamespace(
            content=[
                SimpleNamespace(type="thinking", thinking="...", signature="sig"),
                SimpleNamespace(
                    type="tool_use",
                    id="toolu_1",
                    name="get_forecast",
                    input={"location": "Chennai", "date": "2026-11-20"},
                ),
            ],
            stop_reason="tool_use",
            model="claude-opus-5-5",
            usage=SimpleNamespace(
                input_tokens=1200,
                output_tokens=80,
                cache_read_input_tokens=0,
                cache_creation_input_tokens=0,
                iterations=None,
            ),
        )

    client = SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(create=create)))
    turn = AnthropicModel(client=client).respond(
        "sys", [{"role": "user", "content": "q"}], TOOL_SCHEMAS
    )
    assert (
        captured["betas"] == ["server-side-fallback-2026-07-01"]
        and captured["fallbacks"] == "default"
    )
    assert captured["output_config"] == {"effort": "medium"}
    assert "thinking" not in captured
    assert turn.tool_calls[0]["name"] == "get_forecast"
    assert turn.raw_content[0].type == "thinking"  # passed back unchanged
    assert turn.cost_usd == pytest.approx((1200 * 4 + 80 * 20) / 1e6)


def test_logging_config_uses_log_level_and_file(tmp_path, monkeypatch):
    from agent.logs import logging_config

    monkeypatch.setenv("LOG_LEVEL", "debug")
    monkeypatch.setenv("LOG_FILE", str(tmp_path / "x" / "a.log"))
    cfg = logging_config()
    assert cfg["handlers"]["file"]["filename"] == str(tmp_path / "x" / "a.log")
    assert cfg["handlers"]["file"]["level"] == "DEBUG"
    assert cfg["handlers"]["console"]["level"] == "WARNING"
    assert (tmp_path / "x").is_dir()
    assert set(cfg["loggers"]) == {"agent", "evals", "weather"}


def test_tool_failure_becomes_error_result(ctx, monkeypatch):
    def broken(*_args, **_kwargs):
        raise OSError("disk gone")

    monkeypatch.setattr(ctx.store, "history", broken)
    result, is_error, _ = run_tool(ctx, "get_past_errors", {"lead_days": 2, "window_days": 30})
    assert is_error
    assert "failed unexpectedly" in result["error"]
    assert "disk gone" not in result["error"]


def test_cli_reports_unexpected_failure(monkeypatch, capsys):
    import agent
    from agent import cli

    def broken(_name):
        raise RuntimeError("boom")

    monkeypatch.setattr(agent, "engine_for", broken)
    assert cli.main(["Weather in Chennai?", "--quiet"]) == 1
    assert "error: boom" in capsys.readouterr().err


def test_cli_rejects_bad_date():
    from agent import cli

    with pytest.raises(SystemExit):
        cli.main(["Weather in Chennai?", "--as-of", "20/11/2026"])


def test_console_log_lines_have_no_traceback():
    import logging

    from agent.logs import LOG_FORMAT, ConsoleFormatter

    try:
        raise ValueError("bad")
    except ValueError:
        import sys

        record = logging.LogRecord(
            "agent", logging.ERROR, __file__, 1, "failed", None, sys.exc_info()
        )
    assert "Traceback" not in ConsoleFormatter(LOG_FORMAT).format(record)
    assert "Traceback" in logging.Formatter(LOG_FORMAT).format(record)
