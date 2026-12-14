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


def test_a_crashing_case_is_recorded_and_the_run_continues(monkeypatch):
    def run_case(llm, model_name, case, judge=None):
        if case["id"] == "bad":
            raise OSError("failed to resolve host")
        return {"id": case["id"], "passed": True, "outcome": "answered"}

    monkeypatch.setattr(run_evals, "run_case", run_case)
    cases = [{"id": "bad", "split": "dev"}, {"id": "good", "split": "dev"}]

    rows = run_evals.run_all(None, "m", cases, repeat=1, workers=2, judge=None)

    by_id = {row["id"]: row for row in rows}
    assert by_id["good"]["passed"]
    assert by_id["bad"]["failure_category"] == "infrastructure"
    assert "failed to resolve host" in by_id["bad"]["reason"]


def test_a_crashed_case_is_retried_once_and_can_recover(monkeypatch):
    calls = []

    def run_case(llm, model_name, case, judge=None):
        calls.append(case["id"])
        if calls.count(case["id"]) == 1:
            raise OSError("dns blip")
        return {"id": case["id"], "passed": True, "outcome": "answered"}

    monkeypatch.setattr(run_evals, "run_case", run_case)

    rows = run_evals.run_all(None, "m", [{"id": "a", "split": "dev"}], 1, 1, None)

    assert calls == ["a", "a"]
    assert rows[0]["passed"]
