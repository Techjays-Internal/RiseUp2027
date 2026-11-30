"""Graph wiring test with a scripted fake model: no gateway, no tokens spent.

Checks the loop runs tools, feeds a policy rejection back to the model, writes a trace,
and stops at the step limit.
"""

import dataclasses
import json
from typing import Any

import pytest

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult

from hotel_agent import graph
from hotel_agent.graph import run_complaint
from hotel_agent.store import TicketStore, parse_time


@pytest.fixture
def traces_in_tmp(tmp_path, monkeypatch):
    monkeypatch.setattr(graph, "settings", dataclasses.replace(graph.settings, trace_dir=tmp_path))


class ScriptedModel(BaseChatModel):
    script: list[AIMessage]
    seen: list[Any] = []

    @property
    def _llm_type(self) -> str:
        return "scripted"

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs) -> ChatResult:
        self.seen.append(messages)
        msg = self.script.pop(0) if self.script else AIMessage(content="", tool_calls=[
            {"name": "get_guest", "args": {"guest_ref": "304"}, "id": f"loop-{len(self.seen)}"}])
        msg.usage_metadata = {"input_tokens": 100, "output_tokens": 10, "total_tokens": 110}
        return ChatResult(generations=[ChatGeneration(message=msg)])


def call(name, args, i):
    return AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": f"c{i}"}])


LOG = dict(guest_id="G101", issue_code="no_hot_water", linked_ticket_id="LKV-0101", guest_requested_manager=False,
           reply="Dear Mr Kumar, we are sorry. The Duty Manager will call you within 15 minutes.")


def test_full_loop_with_rejection_then_success(traces_in_tmp):
    model = ScriptedModel(script=[
        call("get_guest", {"guest_ref": "304"}, 1),
        call("lookup_issue_policy", {"issue_code": "no_hot_water"}, 2),
        call("log_ticket", {**LOG, "ticket_type": "new", "severity": "P2", "escalate_to": "none"}, 3),  # wrong
        call("log_ticket", {**LOG, "ticket_type": "overdue", "severity": "P1", "escalate_to": "duty_manager"}, 4),
        AIMessage(content="Logged LKV-0101 as overdue; Duty Manager will call."),
    ], seen=[])
    result = run_complaint("Still no hot water after 2 hours!", "304", parse_time("2026-12-07T12:15"),
                           TicketStore.from_seed(), llm=model)
    assert result.status == "completed"
    assert result.ticket["ticket_type"] == "overdue" and result.ticket["escalate_to"] == "duty_manager"
    assert len(result.rejections) == 1
    assert result.tool_sequence == ["get_guest", "lookup_issue_policy", "log_ticket", "log_ticket"]
    lines = [json.loads(line) for line in open(result.trace_path)]
    assert lines[0]["type"] == "run_start" and lines[-1]["type"] == "run_end"
    assert lines[-1]["model_calls"] == 5 and lines[-1]["input_tokens"] == 500


def test_bad_tool_arguments_are_returned_to_the_model(traces_in_tmp):
    model = ScriptedModel(script=[call("lookup_issue_policy", {"issue_code": "broken_tv"}, 1),
                                  AIMessage(content="done")], seen=[])
    result = run_complaint("TV broken", "304", parse_time("2026-12-07T10:00"), TicketStore.from_seed(), llm=model)
    assert result.status == "completed"
    tool_msg = model.seen[1][-1]
    assert "error" in tool_msg.content.lower()


def test_stops_at_max_steps(traces_in_tmp):
    model = ScriptedModel(script=[], seen=[])  # calls get_guest forever
    result = run_complaint("x", "304", parse_time("2026-12-07T10:00"), TicketStore.from_seed(), llm=model, max_steps=3)
    assert result.status == "max_steps" and result.ticket is None
