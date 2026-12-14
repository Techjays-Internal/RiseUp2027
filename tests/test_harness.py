"""Offline tests for the Week 2 harness: validation, context, memory, self-check, guardrails, retries."""
import json
from types import SimpleNamespace as NS

import httpx
import openai

from triage import agent_raw, llm, memory
from triage.harness import cost_usd, trim_history
from triage.run import review_proposals
from triage.tools import run_tool, validate_args
from triage.trace import Trace
from triage.world import SCENARIOS, World

from test_offline import ScriptedClient, report


def run(replies, scenario="s01_db_connection_leak", max_steps=8, model="fake", **limits):
    client, trace = ScriptedClient(replies), Trace()
    result = agent_raw.run(scenario, model=model, max_steps=max_steps, trace=trace, client=client, **limits)
    return result, trace, client


def events(trace, kind):
    return [e for e in trace.events if e["type"] == kind]


# ---- tools ------------------------------------------------------------------------------------
def test_invalid_args_are_explained_and_traced():
    _, err = validate_args("get_metrics", '{"service": "checkout"}')
    assert "'service' must be one of" in err and "checkout-api" in err
    _, err = validate_args("search_logs", '{"start": "9am"}')
    assert "HH:MM" in err
    result, trace, _ = run([("get_metrics", {"service": "checkout"}), ("search_logs", {"query": "pool"}),
                            ("list_deploys", {}), ("submit_report", report())])
    assert result["status"] == "submitted"
    assert events(trace, "guardrail")[0]["kind"] == "invalid_args"


def test_repeated_log_lines_are_collapsed():
    out = World(SCENARIOS / "s01_db_connection_leak").search_logs("pool exhausted")
    first = out.splitlines()[0]
    assert "distinct lines" in first and "similar," in out
    assert len(out.splitlines()) <= 21


def test_context_is_trimmed_but_recent_steps_kept():
    msgs = [{"role": "system", "content": "s"}]
    for i in range(4):
        msgs.append({"role": "assistant", "content": None,
                     "tool_calls": [{"id": f"c{i}", "type": "function", "function": {"name": "search_logs", "arguments": "{}"}}]})
        msgs.append({"role": "tool", "tool_call_id": f"c{i}", "content": "x" * 4000})
    trimmed = trim_history(msgs, budget_tokens=2500)
    assert trimmed and msgs[2]["content"].startswith("[trimmed: search_logs result")
    assert msgs[-1]["content"] == "x" * 4000 and msgs[-3]["content"] == "x" * 4000


# ---- memory -----------------------------------------------------------------------------------
def test_memory_never_returns_this_incident_or_its_family():
    families = {r["id"]: r["family"] for r in memory.load(SCENARIOS)}
    out = memory.search("db pool exhausted connection leak checkout-api", exclude=SCENARIOS / "s01_db_connection_leak")
    assert "db_connection_leak" not in out
    for sid, fam in families.items():
        if fam == "s01_db_connection_leak":
            assert sid not in out
    other = memory.search("db pool exhausted connection leak", exclude=SCENARIOS / "s06_disk_full")
    assert "db_connection_leak" in other


def test_memory_tool_runs_through_run_tool():
    world = World(SCENARIOS / "s06_disk_full")
    assert "Hints only" in run_tool(world, "search_past_incidents", '{"query": "cache refused connections"}')


# ---- self-check -------------------------------------------------------------------------------
def test_self_check_rejects_invented_quote_then_accepts_real_one():
    result, trace, _ = run([
        ("search_logs", {"query": "pool"}), ("list_deploys", {}),
        ("submit_report", report(evidence=["FATAL: connection leak detected in OrderRepository"])),
        ("submit_report", report()),
    ])
    rejected = [e for e in events(trace, "tool_call") if e["name"] == "submit_report"][0]
    assert "do not appear in any tool result" in rejected["result"] and "OrderRepository" in rejected["result"]
    assert result["status"] == "submitted" and result["steps"] == 4


# ---- guardrails -------------------------------------------------------------------------------
def test_write_actions_are_only_proposed():
    args = {"service": "checkout-api", "version": "v2.14.0", "reason": "pool leak since the deploy"}
    result, trace, _ = run([("search_logs", {"query": "pool"}), ("list_deploys", {}),
                            ("rollback_deploy", args), ("submit_report", report())])
    tool_msg = [e for e in events(trace, "tool_call") if e["name"] == "rollback_deploy"][0]["result"]
    assert "NOT been executed" in tool_msg
    [p] = result["proposals"]
    assert p["action"] == "rollback_deploy" and p["status"] == "pending_approval" and p["args"]["version"] == "v2.14.0"
    assert events(trace, "proposal")[0]["status"] == "pending_approval"
    assert not events(trace, "approval")


def test_human_decision_is_recorded():
    trace = Trace()
    proposals = [{"step": 3, "action": "restart_service", "args": {"service": "cache"}, "reason": "down",
                  "status": "pending_approval"}]
    review_proposals(proposals, trace, ask=lambda _: "n", interactive=True)
    assert proposals[0]["status"] == "denied"
    assert events(trace, "approval")[0]["approved"] is False
    review_proposals([dict(proposals[0], status="pending_approval")], Trace(), interactive=False)  # no terminal: no ask


def test_loop_is_refused_then_stops_the_run():
    same = ("search_logs", {"query": "pool"})
    result, trace, _ = run([same, same, same, same, ("submit_report", report())])
    assert result["status"] == "loop" and result["steps"] == 4
    assert [g["kind"] for g in events(trace, "guardrail")] == ["loop", "loop"]
    results = [e["result"] for e in events(trace, "tool_call")]
    assert results[0] == results[1] and "already called search_logs" in results[2]


def test_token_budget_stops_the_run():
    result, trace, _ = run([("search_logs", {"query": "pool"})] * 5, max_tokens=250)
    assert result["status"] == "budget" and result["steps"] == 3
    assert events(trace, "guardrail")[-1]["kind"] == "budget"


# ---- retries and cost -------------------------------------------------------------------------
class FlakyClient(ScriptedClient):
    """Raises the given errors first, then plays the scripted replies."""

    def __init__(self, errors, replies):
        super().__init__(replies)
        self.errors = list(errors)

    def create(self, **kwargs):
        if self.errors:
            raise self.errors.pop(0)
        return super().create(**kwargs)


def _status_error(code):
    req = httpx.Request("POST", "http://127.0.0.1:8787/v1/chat/completions")
    return openai.APIStatusError("The CLI returned an invalid function-call response.",
                                 response=httpx.Response(code, request=req), body=None)


def test_retries_are_backed_off_and_traced(monkeypatch):
    waits = []
    monkeypatch.setattr(llm, "_sleep", waits.append)
    client = FlakyClient([_status_error(502), _status_error(502)],
                         [("search_logs", {"query": "pool"}), ("list_deploys", {}), ("submit_report", report())])
    trace = Trace()
    result = agent_raw.run("s01_db_connection_leak", model="fake", trace=trace, client=client)
    assert result["status"] == "submitted"
    retries = events(trace, "retry")
    assert [r["attempt"] for r in retries] == [1, 2] and len(waits) == 2 and "502" in retries[0]["error"]
    assert events(trace, "model_call")[0]["attempts"] == 3 and result["totals"]["retries"] == 2


def test_non_retryable_error_is_not_retried(monkeypatch):
    monkeypatch.setattr(llm, "_sleep", lambda s: None)
    client = FlakyClient([_status_error(400)], [])
    result = agent_raw.run("s01_db_connection_leak", model="fake", trace=Trace(), client=client)
    assert result["status"] == "error"


def test_cost_is_estimated_per_model():
    assert cost_usd([("claude/haiku", 100_000, 0)]) == 0.01
    assert cost_usd([("claude/sonnet", 0, 1_000_000)]) == 10.0
    assert cost_usd([("claude/haiku", 200_000, 0)]) == 0.10  # long-prompt rate: 0.2M x $0.50
    assert cost_usd([("fake", 1000, 1000)]) == 0
    result, _, _ = run([("search_logs", {"query": "pool"}), ("list_deploys", {}), ("submit_report", report())],
                       model="claude/haiku")
    assert result["totals"]["cost_usd"] == round(3 * (100 * 0.10 + 20 * 0.50) / 1e6, 6)
    assert "proposals" in result


def test_memory_holds_only_tuning_incidents():
    from triage import memory
    memory.load.cache_clear()
    ids = {r["id"] for r in memory.load()}
    assert ids and all(json.loads((SCENARIOS / i / "expected.json").read_text()).get("split", "tuning") == "tuning"
                       for i in ids)
    assert not any(i.startswith(("s28", "s40", "s53")) for i in ids)
