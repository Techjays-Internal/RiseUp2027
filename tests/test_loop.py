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
    looping = ScriptedModel([[tool_call("search_documents", query=f"topic {i}")] for i in range(50)])  # varied: not a repeat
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


def kinds(result):
    return [json.loads(line)["type"] for line in result.trace_path.read_text().splitlines()]


def test_third_identical_call_is_refused_and_not_run(tmp_path):
    same = ScriptedModel([[tool_call("check_tls", domain="acme.test")]] * 3 + [[tool_call("finish", summary="x")]])
    result = run_assessment(FixtureEnv(CASE), same, trace_dir=tmp_path)
    events = [json.loads(line) for line in result.trace_path.read_text().splitlines()]
    assert sum(e["type"] == "tool_call" and e["name"] == "check_tls" for e in events) == 2
    assert kinds(result).count("repeat_blocked") == 1


def test_a_model_that_keeps_repeating_is_stopped_as_a_loop(tmp_path):
    same = ScriptedModel([[tool_call("check_tls", domain="acme.test")]] * 20)
    result = run_assessment(FixtureEnv(CASE), same, trace_dir=tmp_path)
    assert result.stop_reason == "loop" and result.steps == 5  # 2 allowed + 3 refused


def test_repeated_finish_is_not_a_loop(tmp_path):
    # the finish guard refuses twice by design, with the same arguments each time
    result = run_assessment(FixtureEnv(CASE), ScriptedModel([[tool_call("finish", summary="x")]] * 3), trace_dir=tmp_path)
    assert result.stop_reason == "finished" and result.steps == 3


class Costly(ScriptedModel):
    def complete(self, messages, tools):
        reply = super().complete(messages, tools)
        reply.prompt_tokens, reply.completion_tokens = 100_000, 1_000
        return reply


def test_token_cap_stops_cleanly_and_the_run_is_incomplete(tmp_path):
    from verity.reports.master import risk_rating
    turns = [[tool_call("search_documents", query=f"topic {i}")] for i in range(20)]
    result = run_assessment(FixtureEnv(CASE), Costly(turns), trace_dir=tmp_path, max_tokens=250_000)
    assert result.stop_reason == "budget" and result.steps == 3
    assert risk_rating(result.findings, result.unknowns, result.not_assessed, False) == "Incomplete"


def test_old_tool_results_are_shortened_when_the_conversation_grows():
    from verity.agent.loop import _shrink
    big = "x" * 1000
    msgs = [{"role": "system", "content": "sys"}, {"role": "user", "content": "task"}] + \
           [{"role": "tool", "content": big} for _ in range(10)]
    assert _shrink(msgs, limit=3000) > 0
    assert len(msgs[2]["content"]) < 500 and "shortened" in msgs[2]["content"]  # oldest cut
    assert all(m["content"] == big for m in msgs[-4:])  # newest untouched
    assert _shrink(msgs, limit=10**9) == 0  # under the limit: nothing changes


def test_a_broken_tool_bad_arguments_and_an_empty_result_do_not_crash_the_run(tmp_path):
    class Broken(FixtureEnv):
        def tls(self, domain):
            raise RuntimeError("connection reset by peer, with a stack trace the model must not see")

        def search_documents(self, query):
            return []  # empty result

    turns = [[tool_call("check_tls", domain="acme.test"),  # the tool raises
              {"name": "check_email_security", "arguments": "{not json"},  # malformed arguments
              {"name": "check_http_headers", "arguments": "[]"},  # JSON, but not an object
              tool_call("search_documents", query="backup restore")],  # nothing found
             [tool_call("finish", summary="x")] * 1] + [[tool_call("finish", summary="x")]] * 2
    result = run_assessment(Broken(CASE), ScriptedModel(turns), trace_dir=tmp_path)
    events = [json.loads(line) for line in result.trace_path.read_text().splitlines()]
    results = {e["name"]: e["result"] for e in events if e["type"] == "tool_call"}
    assert results["check_tls"].startswith("ERROR: check_tls failed (RuntimeError)") and "stack trace" not in results["check_tls"]
    assert "not valid JSON" in results["check_email_security"]
    assert results["check_http_headers"].startswith("ERROR")
    assert "No matching" in results["search_documents"]
    assert "check_tls" not in [tool for tool, _ in result.evidence.values()]  # the failed check left no evidence behind
    assert result.stop_reason == "finished" and "TLS/HTTPS" in result.not_assessed


def test_refused_repeats_that_are_not_in_a_row_do_not_stop_the_run(tmp_path):
    a = [tool_call("check_tls", domain="acme.test")]
    turns = [a, a, a] + sum(([[tool_call("search_documents", query=f"topic {i}")], a] for i in range(3)), []) + \
            [[tool_call("finish", summary="x")]] * 3
    result = run_assessment(FixtureEnv(CASE), ScriptedModel(turns), trace_dir=tmp_path)
    assert kinds(result).count("repeat_blocked") == 4 and result.stop_reason == "finished"


def test_a_call_may_be_repeated_after_its_old_result_was_shortened(tmp_path, monkeypatch):
    monkeypatch.setattr("verity.agent.loop._shrink", lambda messages: 1)  # pretend every turn shortened something
    same = ScriptedModel([[tool_call("check_tls", domain="acme.test")]] * 4 + [[tool_call("finish", summary="x")]] * 3)
    result = run_assessment(FixtureEnv(CASE), same, trace_dir=tmp_path)
    assert "repeat_blocked" not in kinds(result)


def test_trace_steps_carry_a_cost_when_prices_are_set_and_none_when_not(tmp_path, monkeypatch):
    turns = [[tool_call("check_tls", domain="acme.test")], [tool_call("finish", summary="x")]] + [[tool_call("finish", summary="x")]] * 2

    def costs(path):
        evs = [json.loads(line) for line in run_assessment(FixtureEnv(CASE), Costly(turns), trace_dir=path).trace_path.read_text().splitlines()]
        return [e["cost_usd"] for e in evs if e["type"] == "model_call"], [e for e in evs if e["type"] == "run_end"][0]["cost_usd"]

    monkeypatch.delenv("VERITY_PRICE_IN_PER_M", raising=False)
    monkeypatch.delenv("VERITY_PRICE_OUT_PER_M", raising=False)
    per_step, total = costs(tmp_path / "a")
    assert per_step and set(per_step) == {None} and total is None
    monkeypatch.setenv("VERITY_PRICE_IN_PER_M", "3")
    monkeypatch.setenv("VERITY_PRICE_OUT_PER_M", "15")
    per_step, total = costs(tmp_path / "b")
    assert set(per_step) == {0.315} and total == round(0.315 * len(per_step), 5)  # 100,000 in * $3 + 1,000 out * $15, per million
