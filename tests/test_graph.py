"""The agent loop with the model API faked at autobi.llm.call_model (the sources are real)."""

from pathlib import Path
from types import SimpleNamespace as NS

import pytest

from autobi import graph, llm


def _response(stop_reason, *blocks):
    return NS(model="claude-opus-5-5", stop_reason=stop_reason, content=list(blocks),
              usage=NS(input_tokens=100, output_tokens=20))


def _tool_use(name, args, id_="tu_1"):
    return NS(type="tool_use", id=id_, name=name, input=args)


def _text(text):
    return NS(type="text", text=text)


@pytest.fixture
def fake_model(monkeypatch, tmp_path):
    def install(responses):
        seen = []

        def call_model(messages, system, tools, model=llm.MODEL):
            seen.append({"messages": list(messages), "system": system, "tools": [t["name"] for t in tools]})
            return responses[len(seen) - 1], 5.0

        monkeypatch.setattr(llm, "call_model", call_model)
        monkeypatch.setattr("autobi.trace.TRACE_DIR", Path(tmp_path / "traces"))
        return seen
    return install


def test_ask_runs_a_tool_then_returns_the_answer(fake_model, workspace):
    seen = fake_model([
        _response("tool_use", _tool_use("run_query", {"source": "billing", "query": "SELECT COUNT(*) FROM plans",
                                                      "save_as": None})),
        _response("end_turn", _text("There are 3 plans.\nANSWER: 3")),
    ])
    trace = graph.ask(workspace, "How many plans?")

    assert trace.answer.endswith("ANSWER: 3") and trace.stopped_by == "end_turn"
    assert [s["type"] for s in trace.steps] == ["model_call", "tool_call", "model_call"]
    assert '"rows": [[3]]' in seen[1]["messages"][-1]["content"][0]["content"]


def test_ask_puts_the_profile_and_notes_in_the_system_prompt(fake_model, workspace):
    workspace.profile_path.write_text("# Profile\nsubscriptions.customer_ref = accounts.account_id")
    seen = fake_model([_response("end_turn", _text("ANSWER: UNKNOWN"))])
    graph.ask(workspace, "anything")

    assert "customer_ref = accounts.account_id" in seen[0]["system"]
    assert "Revenue means paid invoices only." in seen[0]["system"]
    assert "save_profile" not in seen[0]["tools"]


def test_onboard_offers_save_profile_and_reports_it_saved(fake_model, workspace):
    seen = fake_model([
        _response("tool_use", _tool_use("save_profile", {"markdown": "# Profile\nok"})),
        _response("end_turn", _text("Profile saved.")),
    ])
    trace = graph.onboard(workspace)

    assert "save_profile" in seen[0]["tools"] and workspace.profile_path.exists()
    assert trace.engine == "onboard"


def test_step_limit_stops_a_model_that_never_finishes(fake_model, workspace):
    fake_model([_response("tool_use", _tool_use("list_sources", {}, f"tu_{i}")) for i in range(10)])
    trace = graph.ask(workspace, "loop forever", max_steps=3)

    assert trace.stopped_by == "max_steps" and trace.answer.endswith("ANSWER: UNKNOWN")
    assert sum(s["type"] == "model_call" for s in trace.steps) == 3
