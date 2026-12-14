import json
import pathlib
import tempfile
from datetime import datetime

import pytest
from pydantic_ai.messages import ModelResponse, ToolCallPart
from pydantic_ai.models.function import AgentInfo, FunctionModel

from agent.engine import investigate
from agent.schemas import Period
from agent.store import LogStore
from agent.trace import Trace
from evals.fake_model import ScriptedModel, pai_function_model
from evals.graders.code import grade

CASES = pathlib.Path(__file__).resolve().parents[1] / "evals" / "cases" / "dev"
REPORT = ScriptedModel._report


def load(case):
    key = json.loads((CASES / case / "answer.json").read_text())
    store = LogStore.from_parquet(CASES / case / "window.parquet")
    p = key["period"]
    return key, store, Period(start=datetime.fromisoformat(p["start"]), end=datetime.fromisoformat(p["end"]))


def run(case, model, **kw):
    key, store, period = load(case)
    tr = Trace(directory=pathlib.Path(tempfile.mkdtemp(prefix="sherlog-pai-")))
    report, res, tr = investigate(period, store, model=model, trace=tr, engine="pydantic_ai", **kw)
    return key, store, report, res, tr


def out_call(info: AgentInfo, args: dict, i="o") -> ModelResponse:
    return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, args, tool_call_id=i)])


def test_scripted_policy_passes_graders_and_trace_matches_raw_loop_schema():
    key, store, report, res, tr = run("03_sqli_single_a", pai_function_model())
    assert grade(key, report.model_dump(mode="json"), store)["passed"]
    assert res.stop_reason == "submitted" and not report.incomplete and res.steps == 4
    types = [e["type"] for e in tr.events]
    assert types[0] == "run_start" and types[-1] == "run_end" and types.count("model_call") == 4
    tool_events = [e for e in tr.events if e["type"] == "tool_call"]
    assert [e["tool"] for e in tool_events] == ["log_stats", "match_signatures", "query_logs"]
    assert all({"arguments", "latency_ms", "result_chars", "error"} <= set(e) for e in tool_events)
    mc = [e for e in tr.events if e["type"] == "model_call"][0]
    assert {"input_tokens", "output_tokens", "latency_ms", "tool_calls", "model"} <= set(mc)


def test_step_cap_gives_incomplete_partial_report():
    def forever(messages, info: AgentInfo):
        if not info.function_tools:       # the forced-final call has no tools
            return out_call(info, REPORT("unclear", [], "stopped at the step limit"))
        return ModelResponse(parts=[ToolCallPart("log_stats", {"top_n": len(messages)}, tool_call_id=f"c{len(messages)}")])
    _, _, report, res, _ = run("01_benign_a", FunctionModel(forever), max_steps=3)   # new arguments each time: not a loop
    assert res.stop_reason == "max_steps" and report.incomplete and report.summary == "stopped at the step limit"
    assert res.steps <= 3


def test_invalid_schema_is_retried_then_accepted():
    calls = []
    def fn(messages, info):
        calls.append(1)
        return out_call(info, {"verdict": "maybe"} if len(calls) == 1 else REPORT("benign", [], "fine"))
    _, _, report, res, _ = run("01_benign_a", FunctionModel(fn))
    assert len(calls) == 2 and report.verdict.value == "benign" and res.stop_reason == "submitted"


def test_invented_request_ids_rejected_twice_then_accepted_for_the_grader_to_fail():
    calls = []
    def fn(messages, info):
        calls.append(1)
        rep = REPORT("attack", [], "x"); rep["evidence"] = ["r9999999"]
        return out_call(info, rep, f"o{len(calls)}")
    key, store, report, res, _ = run("03_sqli_single_a", FunctionModel(fn))
    assert len(calls) == 3 and res.stop_reason == "submitted"      # 2 rejections, third accepted
    assert "evidence_grounded" in grade(key, report.model_dump(mode="json"), store)["failed"]


def test_invented_ids_corrected_on_retry_are_accepted():
    calls = []
    def fn(messages, info):
        calls.append(1)
        rep = REPORT("benign", [], "x"); rep["evidence"] = ["r9999999"] if len(calls) == 1 else []
        return out_call(info, rep, f"o{len(calls)}")
    _, _, report, res, tr = run("01_benign_a", FunctionModel(fn))
    assert len(calls) == 2 and report.evidence == []
    rejected = [e for e in tr.events if e["type"] == "report_rejected"]
    assert len(rejected) == 1 and rejected[0]["missing"] == ["r9999999"]


def test_model_error_gives_unclear_incomplete_report_not_a_crash():
    def boom(messages, info):
        raise RuntimeError("provider down")
    _, _, report, res, tr = run("01_benign_a", FunctionModel(boom))
    assert res.stop_reason == "model_error" and report.verdict.value == "unclear" and report.incomplete
    assert any(e["type"] == "error" for e in tr.events) and tr.events[-1]["type"] == "run_end"


def test_unknown_tool_and_bad_args_do_not_crash_the_run():
    calls = []
    def fn(messages, info):
        calls.append(1)
        if len(calls) == 1:
            return ModelResponse(parts=[ToolCallPart("query_logs", {"limit": 999}, tool_call_id="a")])
        return out_call(info, REPORT("benign", [], "ok"))
    _, _, report, res, tr = run("01_benign_a", FunctionModel(fn))
    assert res.stop_reason == "submitted"
    tc = [e for e in tr.events if e["type"] == "tool_call"][0]
    assert tc["error"] is True      # {"error","hint"} reached the model; run carried on


@pytest.mark.parametrize("env,expect", [(None, False), ("0", True)])
def test_temperature_only_sent_when_configured(monkeypatch, env, expect):
    seen = {}
    def fn(messages, info):
        seen.update(info.model_settings or {})
        return out_call(info, REPORT("benign", [], "ok"))
    if env is None:
        monkeypatch.delenv("SHERLOG_TEMPERATURE", raising=False)
    else:
        monkeypatch.setenv("SHERLOG_TEMPERATURE", env)
    run("01_benign_a", FunctionModel(fn))
    assert ("temperature" in seen) is expect


def test_litellm_style_model_strings_map_to_native():
    from agent.pai_engine import resolve_model
    assert resolve_model("anthropic/claude-haiku-5-5") == "anthropic:claude-haiku-5-5"
    assert resolve_model("openai/gpt-x") == "openai:gpt-x"
    assert resolve_model("anthropic:already") == "anthropic:already"


def test_missing_api_key_or_unknown_model_degrades_instead_of_crashing(monkeypatch):
    """Pydantic AI resolves the provider at Agent construction; that must not escape as a traceback."""
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_AUTH_TOKEN", raising=False)
    for model in ("anthropic/claude-haiku-5-5", "nonsense-provider/x"):
        _, _, report, res, tr = run("01_benign_a", model)
        assert res.stop_reason == "model_error" and report.verdict.value == "unclear" and report.incomplete
        assert [e["type"] for e in tr.events][-1] == "run_end"
        assert any(e["type"] == "error" for e in tr.events)


def test_connection_error_is_retried_once():
    """Real run: a dropped connection (ModelTimeoutError) killed case 06. Retry the read-only run once."""
    import pathlib
    from pydantic_ai.exceptions import ModelTimeoutError
    from pydantic_ai.models.function import FunctionModel
    from agent.engine import investigate
    from agent.schemas import Period
    from agent.store import LogStore, parse_time
    from evals.fake_model import pai_function_model
    import json
    case = pathlib.Path(__file__).resolve().parents[1] / "evals" / "cases" / "dev" / "12_empty_window"
    key = json.loads((case / "answer.json").read_text())
    good, calls = pai_function_model(), {"n": 0}

    def flaky(messages, info):
        calls["n"] += 1
        if calls["n"] == 1:
            raise ModelTimeoutError("flaky", "boom")
        return good.function(messages, info)

    period = Period(start=parse_time(key["period"]["start"]), end=parse_time(key["period"]["end"]))
    report, run, _ = investigate(period, LogStore.from_parquet(case / "window.parquet"), model=FunctionModel(flaky))
    assert run.report is not None and run.stop_reason == "submitted"


def test_prompt_names_the_tool_the_model_actually_has():
    from agent.pai_engine import SYSTEM_PROMPT
    assert "final_result" in SYSTEM_PROMPT and "submit_report" not in SYSTEM_PROMPT
