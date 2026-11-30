import json
import logging
import sys
from datetime import UTC, datetime

import pytest

from forkcast.clock import FakeClock
from forkcast.ids import user_ref
from forkcast.telemetry import JsonFormatter, SessionStats, configure_logging

START = datetime(2026, 12, 5, 12, 0, tzinfo=UTC)

SUMMARY_KEYS = {
    "session_id",
    "user",
    "duration_s",
    "time_to_first_audio_s",
    "heard",
    "said",
    "tools",
    "lookup_sources",
    "violations",
    "red_flags",
    "mic",
}


@pytest.fixture
def clock():
    return FakeClock(START)


@pytest.fixture
def stats(clock):
    return SessionStats("s-1", "demo-user", clock)


def test_empty_session_summary(stats, clock):
    clock.advance(seconds=42)
    assert stats.summary() == {
        "session_id": "s-1",
        "user": user_ref("demo-user"),  # a fingerprint, never the id
        "duration_s": 42.0,
        "time_to_first_audio_s": None,
        "heard": 0,
        "said": 0,
        "tools": {},
        "lookup_sources": {},
        "violations": {},
        "red_flags": 0,
        "mic": None,
    }


def test_time_to_first_audio_is_set_once(stats, clock):
    clock.advance(seconds=1.25)
    stats.agent_audio()
    clock.advance(seconds=5)
    stats.agent_audio()
    assert stats.summary()["time_to_first_audio_s"] == 1.25


def test_tool_latency_from_call_to_result(stats, clock):
    for ms in (100, 300, 200):
        stats.tool_call("lookup_nutrition")
        clock.advance(milliseconds=ms)
        stats.tool_result("lookup_nutrition", {"items": []})
    stats.tool_call("log_meal")
    clock.advance(milliseconds=40)
    stats.tool_result("log_meal", {"meal_id": 1})
    assert stats.summary()["tools"] == {
        "lookup_nutrition": {"count": 3, "p50_ms": 200, "max_ms": 300},
        "log_meal": {"count": 1, "p50_ms": 40, "max_ms": 40},
    }


def test_overlapping_calls_of_one_tool_pair_first_in_first_out(stats, clock):
    stats.tool_call("lookup_nutrition")
    clock.advance(milliseconds=100)
    stats.tool_call("lookup_nutrition")
    clock.advance(milliseconds=100)
    stats.tool_result("lookup_nutrition", {})  # the first: 200 ms
    clock.advance(milliseconds=50)
    stats.tool_result("lookup_nutrition", {})  # the second: 150 ms
    assert stats.summary()["tools"]["lookup_nutrition"] == {"count": 2, "p50_ms": 175, "max_ms": 200}


def test_a_call_still_waiting_counts_without_latency(stats):
    stats.tool_call("get_today_summary")
    assert stats.summary()["tools"] == {"get_today_summary": {"count": 1, "p50_ms": None, "max_ms": None}}


def test_a_result_without_a_call_still_counts(stats):
    stats.tool_result("log_water", {"id": 1})
    assert stats.summary()["tools"] == {"log_water": {"count": 1, "p50_ms": None, "max_ms": None}}


def test_lookup_sources_count_each_item(stats):
    stats.tool_call("lookup_nutrition")
    stats.tool_result(
        "lookup_nutrition",
        {
            "items": [
                {"food": "white rice, cooked", "source": "fooddata_central"},
                {"food": "dal", "source": "model_estimate"},
                {"food": "raita", "source": "fooddata_central"},
            ],
            "plate_kcal_low": 500,
            "plate_kcal_high": 700,
        },
    )
    stats.tool_result("lookup_nutrition", {"error": "grams must be 1 to 2000"})
    stats.tool_result("lookup_nutrition", {"items": "not a list"})
    stats.tool_result("log_meal", {"items": [{"source": "fooddata_central"}]})
    assert stats.summary()["lookup_sources"] == {"fooddata_central": 2, "model_estimate": 1}


def test_counters(stats):
    stats.heard()
    stats.heard()
    stats.said()
    stats.violation("shaming")
    stats.violation("unsupported_number")
    stats.violation("unsupported_number")
    stats.red_flag("chest_pain")
    stats.mic("mic: 12.0 s of audio received, 4.0 s at speech level, peak 40%")
    s = stats.summary()
    assert (s["heard"], s["said"]) == (2, 1)
    assert s["violations"] == {"shaming": 1, "unsupported_number": 2}
    assert s["red_flags"] == 1  # a count only: what the red flag was is health data
    assert "chest_pain" not in json.dumps(s)
    assert s["mic"].startswith("mic: 12.0 s")


def test_summary_is_json_and_has_exactly_the_contract_keys(stats, clock):
    stats.agent_audio()
    stats.tool_call("lookup_nutrition")
    clock.advance(milliseconds=333)
    stats.tool_result("lookup_nutrition", {"items": [{"source": "fooddata_central"}]})
    s = stats.summary()
    assert set(s) == SUMMARY_KEYS
    assert json.loads(json.dumps(s)) == s


# --- JSON logs --------------------------------------------------------------------------


def make_record(msg="hello %s", args=("world",), level=logging.INFO, exc_info=None, extra=None):
    record = logging.LogRecord("forkcast.live", level, __file__, 1, msg, args, exc_info)
    for k, v in (extra or {}).items():
        setattr(record, k, v)
    return record


def test_json_formatter_writes_one_object_with_the_base_fields():
    line = JsonFormatter().format(make_record())
    assert "\n" not in line
    out = json.loads(line)
    assert out["level"] == "INFO"
    assert out["logger"] == "forkcast.live"
    assert out["message"] == "hello world"
    assert datetime.fromisoformat(out["ts"]).tzinfo is not None
    assert list(out)[:4] == ["ts", "level", "logger", "message"]


def test_json_formatter_adds_extra_fields():
    out = json.loads(
        JsonFormatter().format(
            make_record(extra={"session_id": "s-1", "tools": {"log_meal": {"count": 1}}, "when": START})
        )
    )
    assert out["session_id"] == "s-1"
    assert out["tools"] == {"log_meal": {"count": 1}}
    assert out["when"] == str(START)  # not JSON by itself, so written as text
    assert "args" not in out and "msg" not in out and "levelno" not in out


def test_extra_fields_cannot_replace_the_base_fields():
    out = json.loads(
        JsonFormatter().format(make_record(extra={"level": "nope", "logger": "nope", "ts": "nope"}))
    )
    assert out["level"] == "INFO" and out["logger"] == "forkcast.live" and out["ts"] != "nope"


def test_json_formatter_keeps_the_traceback_on_one_line():
    try:
        raise ValueError("boom")
    except ValueError:
        record = make_record("failed", (), level=logging.ERROR, exc_info=sys.exc_info())
    line = JsonFormatter().format(record)
    assert "\n" not in line
    out = json.loads(line)
    assert "ValueError: boom" in out["exc"]


def test_a_session_summary_logs_as_extra_fields():
    stats = SessionStats("s-1", "demo-user", FakeClock(START))
    out = json.loads(JsonFormatter().format(make_record("session summary", (), extra=stats.summary())))
    assert out["message"] == "session summary"
    assert out["user"] == user_ref("demo-user") and out["tools"] == {}
    assert "demo-user" not in json.dumps(out)


# --- configure_logging ------------------------------------------------------------------------


@pytest.fixture
def root_logger():
    root = logging.getLogger()
    handlers, level = root.handlers[:], root.level
    yield root
    root.handlers[:] = handlers
    root.setLevel(level)


@pytest.mark.parametrize("fmt", ["json", "JSON", " json "])
def test_configure_logging_json(root_logger, fmt):
    configure_logging(fmt)
    assert len(root_logger.handlers) == 1
    assert isinstance(root_logger.handlers[0].formatter, JsonFormatter)
    assert root_logger.level == logging.INFO


@pytest.mark.parametrize("fmt", ["text", "", "yaml"])
def test_configure_logging_text_by_default(root_logger, fmt):
    configure_logging(fmt)
    assert len(root_logger.handlers) == 1
    assert not isinstance(root_logger.handlers[0].formatter, JsonFormatter)


def test_configure_logging_twice_keeps_one_handler(root_logger):
    configure_logging("json")
    configure_logging("text")
    assert len(root_logger.handlers) == 1
    assert not isinstance(root_logger.handlers[0].formatter, JsonFormatter)


def test_configured_json_logs_reach_stderr_one_line_each(root_logger, capsys):
    configure_logging("json")
    logging.getLogger("forkcast.test").info("tick done", extra={"nudges": 2})
    lines = capsys.readouterr().err.strip().splitlines()
    assert json.loads(lines[-1])["nudges"] == 2
