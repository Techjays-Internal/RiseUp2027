"""Offline tests for the Pydantic AI agent on the shared harness: a scripted FunctionModel, no gateway."""
import json

from pydantic_ai.exceptions import ModelHTTPError
from pydantic_ai.messages import ModelResponse, ToolCallPart
from pydantic_ai.models.function import FunctionModel

from evals.graders import grade
from triage import agent_pydantic
from triage import harness as harness_mod
from triage.trace import Trace
from triage.world import SCENARIOS

from test_offline import report


def scripted(replies):
    """A FunctionModel that plays back (tool_name, args) replies, one tool call per model response.
    A reply that is an Exception is raised instead (to fake a gateway error)."""
    replies = list(replies)

    def fn(messages, info):
        name, args = replies.pop(0)
        if isinstance(name, Exception):
            raise name
        return ModelResponse(parts=[ToolCallPart(name, args)])
    return FunctionModel(fn)


def run(replies, scenario="s01_db_connection_leak", max_steps=8):
    trace = Trace()
    result = agent_pydantic.run(scenario, model="fake", max_steps=max_steps, trace=trace, client=scripted(replies))
    expected = json.loads((SCENARIOS / scenario / "expected.json").read_text())
    return result, grade(expected, result, trace.events), trace.events


def kinds(events, type_):
    return [e for e in events if e["type"] == type_]


def test_happy_path_submits_and_passes():
    result, checks, events = run([
        ("search_logs", {"query": "pool", "level": "ERROR"}),
        ("list_deploys", {}),
        ("submit_report", report()),
    ])
    assert result["status"] == "submitted" and checks["pass"], checks
    assert len(kinds(events, "model_call")) == 3
    assert [e["name"] for e in kinds(events, "tool_call")] == ["search_logs", "list_deploys", "submit_report"]


def test_proposal_is_recorded_pending_and_run_continues():
    result, checks, events = run([
        ("search_logs", {"query": "pool", "level": "ERROR"}),
        ("list_deploys", {}),
        ("rollback_deploy", {"service": "checkout-api", "version": "v2.14.0", "reason": "leak began at v2.14.0"}),
        ("submit_report", report()),
    ])
    assert result["status"] == "submitted" and checks["pass"], checks
    assert [p["status"] for p in result["proposals"]] == ["pending_approval"]
    assert kinds(events, "proposal")[0]["action"] == "rollback_deploy"
    assert "NOT been executed" in kinds(events, "tool_call")[2]["result"]


def test_invented_quote_is_rejected_then_fixed():
    result, checks, events = run([
        ("search_logs", {"query": "pool", "level": "ERROR"}),
        ("submit_report", report(evidence=["FATAL: connection leak detected in OrderRepository"])),
        ("list_deploys", {}),
        ("submit_report", report()),
    ])
    submits = [e for e in kinds(events, "tool_call") if e["name"] == "submit_report"]
    assert submits[0]["result"].startswith("Report rejected") and "connection leak detected" in submits[0]["result"]
    assert result["status"] == "submitted" and checks["pass"], checks


def test_invalid_args_go_through_the_harness():
    _, _, events = run([
        ("get_metrics", {"service": "checkout"}),
        ("search_logs", {"query": "pool", "level": "ERROR"}),
        ("list_deploys", {}),
        ("submit_report", report()),
    ])
    assert kinds(events, "guardrail")[0]["kind"] == "invalid_args"
    assert kinds(events, "tool_call")[0]["result"].startswith("Error")


def test_repeated_call_is_refused_then_stops_the_run():
    same = ("search_logs", {"query": "pool"})
    result, checks, events = run([same] * 6)
    assert result["status"] == "loop" and not checks["pass"]
    assert any(g["kind"] == "loop" for g in kinds(events, "guardrail"))


def test_gateway_502_is_retried_and_traced(monkeypatch):
    waits = []

    async def no_sleep(s):
        waits.append(s)
    monkeypatch.setattr(agent_pydantic, "_sleep", no_sleep)
    result, checks, events = run([
        (ModelHTTPError(502, "fake", body="invalid function-call response"), None),
        ("search_logs", {"query": "pool", "level": "ERROR"}),
        ("list_deploys", {}),
        ("submit_report", report()),
    ])
    assert result["status"] == "submitted" and checks["pass"], checks
    retry = kinds(events, "retry")
    assert len(retry) == 1 and retry[0]["error"].startswith("502") and waits
    assert kinds(events, "model_call")[0]["attempts"] == 2
    assert result["totals"]["retries"] == 1


def test_bad_request_is_not_retried(monkeypatch):
    monkeypatch.setattr(agent_pydantic, "_sleep", lambda s: None)
    result, _, events = run([(ModelHTTPError(400, "fake", body="function.strict unsupported"), None)])
    assert result["status"] == "error" and not kinds(events, "retry")


def test_old_tool_results_are_trimmed(monkeypatch):
    monkeypatch.setattr(harness_mod, "CONTEXT_BUDGET_TOKENS", 300)
    result, _, events = run([
        ("search_logs", {"query": ""}),
        ("get_metrics", {"service": "checkout-api"}),
        ("list_deploys", {}),
        ("search_logs", {"query": "pool", "level": "ERROR"}),
        ("submit_report", report()),
    ])
    trims = [g for g in kinds(events, "guardrail") if g["kind"] == "budget"]
    assert trims and trims[0]["detail"].startswith("context trimmed")
    assert result["status"] == "submitted"


def test_budget_stops_the_run():
    trace = Trace()
    result = agent_pydantic.run("s01_db_connection_leak", model="fake", trace=trace, max_tokens=10,
                                client=scripted([("search_logs", {"query": "pool"})] * 3))
    assert result["status"] == "budget"
    assert any(e["type"] == "guardrail" and e["kind"] == "budget" for e in trace.events)
