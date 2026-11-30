import json

from tests.test_env import CASE
from verity.sources.env import FixtureEnv
from verity.agent.llm import ScriptedModel, tool_call
from verity.agent.loop import run_assessment


def core():
    """The workflow steps finish requires (the rest of each script's checks happen around them)."""
    return [tool_call("check_tls", domain="acme.test"), tool_call("check_http_headers", domain="acme.test"),
            tool_call("check_breach_database", domain="acme.test"), tool_call("research_company", query="Acme breach"),
            tool_call("run_exposure_check", domain="acme.test")]


def script():
    return ScriptedModel([
        [tool_call("check_email_security", domain="acme.test")],
        [tool_call("record_finding", weakness="no_dmarc",
                   evidence=[{"source_id": "S1", "quote": "DMARC record: none found"}])],
        [tool_call("record_finding", weakness="no_mfa",  # fabricated: no such evidence yet
                   evidence=[{"source_id": "S1", "quote": "MFA is not required"}])],
        [tool_call("search_documents", query="backup restore tested")],
        [tool_call("record_finding", weakness="no_backup_testing",
                   evidence=[{"source_id": "S2", "quote": "Restores have never been tested"}])],
        core(),
        [tool_call("finish", summary="Two weaknesses found.")],
    ])


def test_loop_runs_tools_until_finish(tmp_path):
    result = run_assessment(FixtureEnv(CASE), script(), trace_dir=tmp_path)
    assert result.stop_reason == "finished"
    assert [f.weakness for f in result.findings] == ["no_dmarc", "no_backup_testing"]
    assert result.rejected == 1
    assert result.steps == 7


def test_trace_records_model_and_tool_events(tmp_path):
    result = run_assessment(FixtureEnv(CASE), script(), trace_dir=tmp_path)
    events = [json.loads(line) for line in result.trace_path.read_text().splitlines()]
    kinds = [e["type"] for e in events]
    assert kinds[0] == "run_start" and kinds[-1] == "run_end"
    assert kinds.count("model_call") == 7 and kinds.count("tool_call") == 11
    tool = next(e for e in events if e["type"] == "tool_call")
    assert {"name", "args", "latency_ms", "result_chars", "status"} <= tool.keys()
    model = next(e for e in events if e["type"] == "model_call")
    assert {"prompt_tokens", "completion_tokens", "latency_ms"} <= model.keys()


def test_max_steps_stops_cleanly(tmp_path):
    looping = ScriptedModel([[tool_call("check_tls", domain="acme.test")]] * 50)
    result = run_assessment(FixtureEnv(CASE), looping, trace_dir=tmp_path, max_steps=5)
    assert result.stop_reason == "max_steps" and result.steps == 5


def test_model_that_stops_calling_tools_is_nudged_then_stopped(tmp_path):
    silent = ScriptedModel([[], [], []])
    result = run_assessment(FixtureEnv(CASE), silent, trace_dir=tmp_path)
    assert result.stop_reason == "no_tool_calls"


def test_assistant_messages_without_tool_calls_omit_the_field(tmp_path):
    seen = []

    class Spy(ScriptedModel):
        def complete(self, messages, tools):
            seen.append([m for m in messages if m["role"] == "assistant"])
            return super().complete(messages, tools)

    run_assessment(FixtureEnv(CASE), Spy([[], [tool_call("finish", summary="x")]]), trace_dir=tmp_path)
    assert all("tool_calls" not in m or m["tool_calls"] for msgs in seen for m in msgs)


def test_evidence_from_the_same_turn_is_rejected(tmp_path):
    # Model checks email and, in the same turn, cites S1 before it could have read it.
    same_turn = ScriptedModel([
        [tool_call("check_email_security", domain="acme.test"),
         tool_call("record_finding", weakness="no_dmarc", evidence=[{"source_id": "S1", "quote": "DMARC record: none found"}])],
        [tool_call("finish", summary="x")],
    ])
    result = run_assessment(FixtureEnv(CASE), same_turn, trace_dir=tmp_path)
    assert result.findings == [] and result.rejected == 1


def test_calls_after_finish_in_same_turn_are_ignored(tmp_path):
    m = ScriptedModel([[tool_call("check_email_security", domain="acme.test"), tool_call("search_documents", query="mfa")]
                       + core(), [tool_call("finish", summary="x"), tool_call("check_tls", domain="acme.test")]])
    result = run_assessment(FixtureEnv(CASE), m, trace_dir=tmp_path)
    events = [json.loads(l) for l in result.trace_path.read_text().splitlines()]
    assert [e["name"] for e in events if e["type"] == "tool_call"][-1] == "finish"
