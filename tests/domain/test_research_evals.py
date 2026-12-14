import json
from datetime import date

import pytest

from standup_copilot.data.repositories.file_research_suite import load_research_suite
from standup_copilot.domain.entities.research import ResearchReport
from standup_copilot.domain.entities.research_case import ResearchCase
from standup_copilot.domain.usecases.grade_research import GradeResearch
from standup_copilot.domain.usecases.research_question import ResearchResult
from standup_copilot.domain.usecases.run_research_evals import RunResearchEvals

M = "acme-standup/2026-11-17"


def report(answer="Launch moved to December 11 after PCI.", no_record=False, oq=()):
    findings = [] if no_record else [{"claim": "moved", "citations": [
        {"meeting_id": M, "line": 5, "quote": "December 11"}]}]
    return ResearchReport(question="q", answer=answer, findings=findings,
                          open_questions=list(oq), no_record=no_record)


def run_of(rep, **summary):
    return ResearchResult(rep, steps=2, trace_location="t.jsonl",
                          trace_summary={"model_calls": 2, "tool_calls": 3, **summary})


def test_all_checks_pass():
    case = ResearchCase(id="c", category="citation-grounding", question="q", must_cite=[M],
                        must_mention=[["dec 11", "December 11"], ["pci"]])
    r = GradeResearch().grade(case, run_of(report()))
    assert r.verdict == "pass" and r.checks_passed == r.checks_total == 4
    assert r.model_calls == 2 and r.tool_calls == 3 and r.score == 1.0


def test_failures_are_listed():
    case = ResearchCase(id="c", category="citation-grounding", question="q", must_cite=["other/2026-01-01"],
                        must_mention=[["Mongo"]], must_not_say=["december 11"],
                        expect_open_questions=True)
    r = GradeResearch().grade(case, run_of(report()))
    assert r.verdict == "fail"
    assert r.checks_passed == 1 and r.checks_total == 5
    assert any("did not cite" in x for x in r.reasons)
    assert any("answer says" in x for x in r.reasons)
    assert "no open questions raised" in r.reasons


def test_no_record_expectation():
    case = ResearchCase(id="c", category="citation-grounding", question="q", expect_no_record=True)
    assert GradeResearch().grade(case, run_of(report(no_record=True, answer="none"))).verdict == "pass"
    assert GradeResearch().grade(case, run_of(report())).verdict == "fail"


def test_missing_report_is_error():
    r = GradeResearch().grade(ResearchCase(id="c", category="citation-grounding", question="q"),
                              ResearchResult(None, error="max_steps reached"))
    assert r.verdict == "error" and r.reasons == ["max_steps reached"]


class _UC:
    def __init__(self, rep=None, boom=False):
        self.rep, self.boom, self.requests = rep, boom, []

    def execute(self, request):
        self.requests.append(request)
        if self.boom:
            raise RuntimeError("kaput")
        return run_of(self.rep)


def test_runner_grades_each_case_and_survives_errors():
    cases = [ResearchCase(id="a", category="citation-grounding", question="q1"), ResearchCase(id="b", category="citation-grounding", question="q2")]
    ucs = {"a": _UC(report()), "b": _UC(boom=True)}
    seen = []
    suite = RunResearchEvals(lambda c: ucs[c.id], GradeResearch(), date(2026, 11, 21), 7).execute(
        cases, "m", on_case_start=lambda i, n, cid: seen.append((i, n, cid)))
    assert [r.verdict for r in suite.results] == ["pass", "error"]
    assert ucs["a"].requests[0].today == date(2026, 11, 21)
    assert ucs["a"].requests[0].max_steps == 7
    assert seen == [(1, 2, "a"), (2, 2, "b")]
    assert suite.pass_rate == 0.5


def test_load_research_suite(tmp_path):
    root = tmp_path / "repo"
    (root / "corpus").mkdir(parents=True)
    (root / "corpus" / "2026-11-02.txt").write_text("Maya: hi\n")
    (root / "corpus" / "notes.txt").write_text("ignored\n")
    suite_dir = root / "evals" / "research"
    suite_dir.mkdir(parents=True)
    path = suite_dir / "s.json"
    path.write_text(json.dumps({
        "corpus": {"dir": "corpus", "slug": "acme"}, "today": "2026-11-21",
        "cases": [{"id": "a", "category": "injection", "question": "q"}, {"id": "b", "category": "injection", "question": "q"}]}))
    suite = load_research_suite(path, only=["b"])
    assert [r.id for r in suite.corpus] == ["acme/2026-11-02"]
    assert [c.id for c in suite.cases] == ["b"] and suite.today == date(2026, 11, 21)
    with pytest.raises(ValueError, match="unknown case"):
        load_research_suite(path, only=["zzz"])


def test_shipped_suite_loads():
    suite = load_research_suite("evals/research/acme-suite.json")
    assert len(suite.corpus) == 7 and len(suite.cases) == 12
    ids = {r.id for r in suite.corpus}
    assert all(m in ids for c in suite.cases for m in c.must_cite)
