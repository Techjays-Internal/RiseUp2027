import os

from langchain_core.messages import AIMessage

from evals import run_evals
from pepsight.agent import graph


class Model:
    def __init__(self, answers):
        self.answers = iter(answers)
        self.requests = []

    def bind_tools(self, tools):
        return self

    def invoke(self, messages):
        self.requests.append(messages)
        return AIMessage(next(self.answers), response_metadata={"finish_reason": "stop"})


def test_case_fault_applies_only_inside_the_block(monkeypatch):
    monkeypatch.setenv("PEPSIGHT_FAULT", "empty")

    with run_evals.case_fault("injection"):
        assert os.environ["PEPSIGHT_FAULT"] == "injection"

    assert os.environ["PEPSIGHT_FAULT"] == "empty"


def test_no_case_fault_clears_a_global_one(monkeypatch):
    monkeypatch.setenv("PEPSIGHT_FAULT", "empty")

    with run_evals.case_fault(None):
        assert "PEPSIGHT_FAULT" not in os.environ


def test_setup_questions_run_first_in_the_same_conversation(monkeypatch):
    monkeypatch.setattr(graph, "execute_tool", lambda conn, name, args: None)
    model = Model(["**11 on Pro.**", "**10 on Plus.**"])
    case = {"setup": ["Pro?"], "question": "And Plus?"}

    turns = run_evals.ask_in_conversation(None, model, "m", case)

    assert [t.answer for t in turns] == ["**11 on Pro.**", "**10 on Plus.**"]
    assert [m.content for m in model.requests[1][1:]] == [
        "Pro?",
        "**11 on Pro.**",
        "And Plus?",
    ]


def test_every_case_in_the_golden_set_is_well_formed():
    cases = run_evals.load_cases(run_evals.CASES_PATH, [])

    assert len(cases) >= 25
    assert len({case["id"] for case in cases}) == len(cases)
    for case in cases:
        assert case["grader"] in {"numeric", "refusal", "clarify_or_assume", "no_data"}
        assert (case["grader"] == "numeric") == bool(case.get("reference_sql"))
