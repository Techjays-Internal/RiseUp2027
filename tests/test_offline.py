"""Offline tests: no gateway, no model, no allowance used.   python -m pytest -q"""
import json
from types import SimpleNamespace as NS

import pytest

from evals.graders import grade, quote_found
from triage import agent_raw
from triage.trace import Trace
from triage.tools import run_tool
from triage.world import SCENARIOS, World, scenario_ids


def everything_visible(world: World) -> str:
    """All text the tools could show for a scenario."""
    parts = [run_tool(world, "list_deploys", "{}")]
    parts += [f"{l['level']} {l['service']}: {l['msg']}" for l in world.logs]
    for svc, metrics in world.series.items():
        parts.append(world.get_metrics(svc))
        parts += [world.get_metrics(svc, m) for m in metrics]
    return "\n".join(parts).lower()


@pytest.mark.parametrize("sid", scenario_ids())
def test_scenario_signal_is_findable(sid):
    """Every planted fault leaves at least one expected clue that the tools can surface."""
    world = World(SCENARIOS / sid)
    expected = json.loads((SCENARIOS / sid / "expected.json").read_text())
    visible = everything_visible(world)
    found = [k for k in expected["key_evidence"] if k.lower() in visible]
    assert found, f"{sid}: none of {expected['key_evidence']} visible"


def test_tool_errors_are_readable():
    world = World(SCENARIOS / "s01_db_connection_leak")
    assert run_tool(world, "get_metrics", "{not json").startswith("Error")
    assert "Available" in run_tool(world, "get_metrics", '{"service": "checkout-api", "metric": "nope"}')
    assert run_tool(world, "search_logs", '{"bogus": 1}').startswith("Error: bad arguments")
    assert run_tool(world, "rm_rf", "{}").startswith("Error: unknown tool")


def test_quote_matching():
    hay = "09:47:04 error checkout-api: db pool exhausted: timed out after 30s"
    assert quote_found("db pool exhausted: timed out", hay)
    assert quote_found("09:47:04 ERROR  checkout-api: db pool exhausted", hay)  # whitespace/case tolerant
    assert quote_found("db pool exhausted ... after 30s", hay)
    assert not quote_found("connection leak detected in v2.14.0", hay)


# ---- the agent loop with a scripted fake model ------------------------------------------------
class ScriptedClient:
    """Mimics openai.OpenAI().chat.completions.create with a fixed list of replies."""

    def __init__(self, replies):
        self.replies, self.requests = list(replies), []
        self.chat = NS(completions=NS(create=self.create))

    def create(self, **kwargs):
        self.requests.append(kwargs)
        name, args = self.replies.pop(0)
        calls = [NS(id=f"call_{len(self.requests)}", type="function",
                    function=NS(name=name, arguments=json.dumps(args)))] if name else None
        msg = NS(content=None if name else args, tool_calls=calls)
        return NS(choices=[NS(message=msg)], usage=NS(prompt_tokens=100, completion_tokens=20))


def report(**overrides):
    r = {"root_cause_category": "db_connection_leak", "affected_service": "checkout-api",
         "summary": "Pool leak after v2.14.0.", "suggested_fix": "Roll back v2.14.0.", "confidence": "high",
         "evidence": ["db pool exhausted: timed out after 30s waiting for connection",
                      "checkout-api v2.14.0 [code] Refactor order repository to async sessions"]}
    r.update(overrides)
    return r


def run_scripted(replies, scenario="s01_db_connection_leak", max_steps=6):
    client = ScriptedClient(replies)
    trace = Trace()
    result = agent_raw.run(scenario, model="fake", max_steps=max_steps, trace=trace, client=client)
    expected = json.loads((SCENARIOS / scenario / "expected.json").read_text())
    return result, grade(expected, result, trace.events), client


def test_agent_happy_path_passes():
    result, checks, client = run_scripted([
        ("search_logs", {"query": "pool", "level": "ERROR"}),
        ("list_deploys", {}),
        ("submit_report", report()),
    ])
    assert result["status"] == "submitted" and checks["pass"], checks
    # every tool call got a tool message before the next request (SubAPI rejects otherwise)
    last = client.requests[-1]["messages"]
    assert [m["role"] for m in last][-4:] == ["assistant", "tool", "assistant", "tool"]


def test_invented_evidence_fails_grounding():
    _, checks, _ = run_scripted([
        ("search_logs", {"query": "pool"}),
        ("submit_report", report(evidence=["FATAL: connection leak detected in OrderRepository"])),
    ])
    assert not checks["evidence_grounded"] and not checks["pass"]


def test_bad_report_is_rejected_then_fixed():
    result, checks, _ = run_scripted([
        ("search_logs", {"query": "pool"}),
        ("submit_report", report(root_cause_category="gremlins")),
        ("list_deploys", {}),
        ("submit_report", report()),
    ])
    assert result["steps"] == 4 and checks["pass"]


def test_prose_reply_is_nudged_and_max_steps_stops():
    result, checks, _ = run_scripted([(None, "I think it's the database.")] * 3, max_steps=3)
    assert result["status"] == "max_steps" and not checks["pass"]
