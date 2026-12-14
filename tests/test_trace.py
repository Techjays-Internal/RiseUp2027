import json
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from forkcast.clock import FakeClock
from forkcast.trace import KINDS, Tracer, format_call, summarize_result, tokens_from_usage

T0 = datetime(2026, 12, 4, 8, 30, tzinfo=UTC)


def lines(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def test_steps_are_numbered_json_lines_with_the_common_fields(tmp_path):
    path = tmp_path / "run.jsonl"
    tracer = Tracer(str(path), run_id="r1", clock=FakeClock(T0))
    tracer.step("model_call", model="offline", latency_ms=1.234, tokens=None)
    tracer.step("tool_call", name="log_water", args={"ml": 250})
    got = lines(path)
    assert [s["step"] for s in got] == [1, 2]
    assert got[0] == {
        "ts": "2026-12-04T08:30:00.000+00:00",
        "run_id": "r1",
        "step": 1,
        "kind": "model_call",
        "latency_ms": 1.2,
        "tokens": None,
        "model": "offline",
    }
    assert got[1]["latency_ms"] is None and got[1]["tokens"] is None
    assert got[1]["name"] == "log_water" and got[1]["args"] == {"ml": 250}


def test_default_path_is_traces_run_id_jsonl(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    tracer = Tracer(None, run_id="abc", clock=FakeClock(T0))
    tracer.step("final", text="hi")
    assert tracer.display == "traces/abc.jsonl"
    assert lines(tmp_path / "traces" / "abc.jsonl")[0]["kind"] == "final"


def test_run_id_is_generated_from_the_clock():
    tracer = Tracer("-", clock=FakeClock(T0))
    assert tracer.run_id.startswith("20261204-083000-")
    assert Tracer("-", clock=FakeClock(T0)).run_id != tracer.run_id


def test_dash_writes_to_stderr(capsys):
    tracer = Tracer("-", run_id="r", clock=FakeClock(T0), keep_text=True)
    tracer.step("final", text="ok")
    err = capsys.readouterr().err
    assert json.loads(err)["text"] == "ok"
    assert tracer.display == "stderr"


def test_unknown_kind_is_refused(tmp_path):
    tracer = Tracer(str(tmp_path / "t.jsonl"), run_id="r", clock=FakeClock(T0))
    with pytest.raises(ValueError, match="kind"):
        tracer.step("thinking")
    assert set(KINDS) == {"model_call", "tool_call", "tool_result", "final", "summary"}


def test_tokens_come_from_usage_metadata():
    usage = SimpleNamespace(prompt_token_count=812, candidates_token_count=31, total_token_count=843)
    assert tokens_from_usage(usage) == {"prompt": 812, "output": 31, "total": 843}
    assert tokens_from_usage(None) is None


def test_thinking_tokens_count_as_output_because_they_are_billed_as_output():
    usage = SimpleNamespace(
        prompt_token_count=3000, candidates_token_count=40, thoughts_token_count=600, total_token_count=3640
    )
    assert tokens_from_usage(usage) == {"prompt": 3000, "output": 640, "total": 3640}
    thinking_only = SimpleNamespace(
        prompt_token_count=10, candidates_token_count=None, thoughts_token_count=5, total_token_count=15
    )
    assert tokens_from_usage(thinking_only) == {"prompt": 10, "output": 5, "total": 15}


def test_format_call_shows_json_args():
    assert format_call("log_water", {"ml": 250}) == "log_water(ml=250)"
    assert format_call("get_today_summary", {}) == "get_today_summary()"
    assert format_call("remember", {"text": "Likes chai.", "kind": "preference"}) == (
        'remember(text="Likes chai.", kind="preference")'
    )


LOOKUP = {
    "items": [
        {
            "food": "egg, boiled",
            "grams": 100,
            "kcal_low": 120,
            "kcal_high": 160,
            "matched_name": "Egg, whole, boiled or poached",
            "source": "fooddata_central",
        },
        {
            "food": "apple",
            "grams": 180,
            "kcal_low": 70,
            "kcal_high": 120,
            "matched_name": None,
            "source": "model_estimate",
        },
    ],
    "plate_kcal_low": 190,
    "plate_kcal_high": 280,
    "confidence": "low",
}


@pytest.mark.parametrize(
    ("name", "result", "want"),
    [
        (
            "lookup_nutrition",
            LOOKUP,
            "plate 190–280 kcal (low confidence): egg, boiled 100 g → FoodData Central "
            '"Egg, whole, boiled or poached" 120–160 kcal; apple 180 g → no database match, '
            "model estimate 70–120 kcal",
        ),
        (
            "log_meal",
            {"meal_id": 3, "duplicate": False, "kcal_low": 190, "kcal_high": 260, "confidence": "high"},
            "saved meal 3: 190–260 kcal (high confidence)",
        ),
        (
            "log_meal",
            {"meal_id": 3, "duplicate": True, "kcal_low": 190, "kcal_high": 260, "confidence": "high"},
            "already logged as meal 3 (190–260 kcal)",
        ),
        (
            "update_meal",
            {"meal_id": 3, "updated": True, "kcal_low": 100, "kcal_high": 140, "confidence": "high"},
            "updated meal 3: 100–140 kcal",
        ),
        (
            "log_water",
            {"logged": True, "this_drink_ml": 250, "total_today_ml": 250, "goal_ml": 2000},
            "water today 250 of 2000 ml",
        ),
        (
            "get_today_summary",
            {
                "meals": [{"label": "breakfast"}],
                "kcal_low": 190,
                "kcal_high": 260,
                "water_ml": 0,
                "water_goal_ml": 2000,
            },
            "meals: breakfast; 190–260 kcal; water 0 of 2000 ml",
        ),
        ("remember", {"remembered": True, "memory_id": 7}, "remembered (memory_id 7)"),
        ("forget", {"forgotten": True}, "forgotten"),
        (
            "update_profile",
            {"updated": True, "profile": {"name": None, "allergies": "peanuts", "water_goal_ml": 2000}},
            "profile saved (allergies: peanuts)",
        ),
        (
            "log_water",
            {"logged": False, "error": "ml must be a whole number."},
            "error: ml must be a whole number.",
        ),
        ("mystery", {"a": 1}, '{"a": 1}'),
        ("mystery", "not a dict", "not a dict"),
    ],
)
def test_summarize_result(name, result, want):
    assert summarize_result(name, result) == want


def test_summary_totals_steps_tokens_cost_and_time(tmp_path):
    path = tmp_path / "run.jsonl"
    tracer = Tracer(str(path), run_id="r1", clock=FakeClock(T0))
    tracer.step(
        "model_call", latency_ms=400, tokens={"prompt": 900, "output": 12, "total": 912}, cost_usd=0.0003
    )
    tracer.step("tool_call", name="log_water", args={"ml": 250})
    tracer.step("tool_result", name="log_water", latency_ms=2)
    tracer.step(
        "model_call", latency_ms=300, tokens={"prompt": 950, "output": 8, "total": 958}, cost_usd=0.0003
    )
    tracer.step("final", text="Done.", latency_ms=710)
    summary = tracer.summary()
    assert summary["kind"] == "summary" and summary["step"] == 6
    assert summary["model_calls"] == 2 and summary["tool_calls"] == 1
    assert summary["tokens"] == {"prompt": 1850, "output": 20, "total": 1870}
    assert summary["cost_usd"] == pytest.approx(0.0006)
    assert summary["latency_ms"] == 710.0
    assert lines(path)[-1] == summary


def test_summary_cost_is_unknown_when_any_model_call_is_unpriced(tmp_path):
    tracer = Tracer(str(tmp_path / "run.jsonl"), run_id="r1", clock=FakeClock(T0))
    tracer.step("model_call", latency_ms=1, tokens={"prompt": 1, "output": 1, "total": 2}, cost_usd=0.001)
    tracer.step("model_call", latency_ms=1, tokens=None, cost_usd=None)
    tracer.step("final", text="x", latency_ms=2)
    summary = tracer.summary()
    assert summary["cost_usd"] is None


def test_summary_tokens_are_null_when_no_model_reported_any(tmp_path):
    tracer = Tracer(str(tmp_path / "run.jsonl"), run_id="r1", clock=FakeClock(T0))
    tracer.step("model_call", latency_ms=1, tokens=None, cost_usd=0.0)
    tracer.step("final", text="x", latency_ms=1)
    summary = tracer.summary()
    assert summary["tokens"] is None and summary["cost_usd"] == 0.0


# --- Week 3: no typed text in a trace unless transcripts are switched on (Week 2 open item) ------


def _read(tmp_path):
    return [json.loads(x) for x in (tmp_path / "t.jsonl").read_text().splitlines()]


def test_a_trace_keeps_the_steps_but_not_the_words_by_default(tmp_path, monkeypatch):
    monkeypatch.delenv("FORKCAST_LOG_TRANSCRIPTS", raising=False)
    t = Tracer(str(tmp_path / "t.jsonl"), run_id="r", clock=FakeClock(datetime(2026, 12, 14, tzinfo=UTC)))
    t.step("model_call", model="m", text="That's about 120 to 160 calories.", tokens={"total": 5})
    t.step("final", user="I had two eggs.", text="That's about 120 to 160 calories.", latency_ms=5)
    call, final = _read(tmp_path)
    assert "text" not in call and call["text_chars"] == 33 and call["tokens"] == {"total": 5}
    assert "user" not in final and "text" not in final
    assert final["user_chars"] == 15 and final["text_chars"] == 33
    assert "eggs" not in (tmp_path / "t.jsonl").read_text()


def test_transcripts_on_or_an_explicit_keep_text_keeps_the_words(tmp_path, monkeypatch):
    monkeypatch.setenv("FORKCAST_LOG_TRANSCRIPTS", "1")
    t = Tracer(str(tmp_path / "t.jsonl"), run_id="r", clock=FakeClock(datetime(2026, 12, 14, tzinfo=UTC)))
    t.step("final", user="I had two eggs.", text="Nice.", latency_ms=5)
    assert _read(tmp_path)[0]["user"] == "I had two eggs."
    monkeypatch.delenv("FORKCAST_LOG_TRANSCRIPTS")
    kept = Tracer(
        str(tmp_path / "k.jsonl"),
        run_id="k",
        clock=FakeClock(datetime(2026, 12, 14, tzinfo=UTC)),
        keep_text=True,
    )
    kept.step("final", user="hi", text="hello", latency_ms=1)
    assert json.loads((tmp_path / "k.jsonl").read_text())["text"] == "hello"
