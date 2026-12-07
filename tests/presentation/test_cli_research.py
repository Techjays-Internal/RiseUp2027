import json
from datetime import date
from pathlib import Path

import pytest

from standup_copilot.domain.entities.research import ResearchReport
from standup_copilot.domain.repositories.agent_engine import AgentOutcome, AgentRequest
from standup_copilot.domain.repositories.research_engine import ResearchEngine, ResearchOutcome
from standup_copilot.presentation import cli, di

REPO = Path(__file__).resolve().parents[2]
CORPUS = REPO / "examples" / "meetings" / "acme-standup"


class FakeResearchEngine(ResearchEngine):
    """Cites line 1 of the first archived meeting, after one real tool call."""
    def __init__(self, *args, **kw):
        pass

    def run(self, request, toolbox, validator, tracer):
        listing = json.loads(toolbox.execute("list_meetings", {}))
        tracer.log("model", "fake", None, None, tokens_in=10, tokens_out=3, latency_ms=4)
        if not listing["meetings"]:
            return ResearchOutcome(ResearchReport(
                question=request.question, answer="Nothing archived.", no_record=True), 1, None)
        mid = listing["meetings"][0]["meeting_id"]
        line = json.loads(toolbox.execute("read_meeting", {"meeting_id": mid, "start": 1, "end": 1}))
        quote = line["lines"][0]["text"][:20]
        report, errors = validator.validate({"answer": "Planned for November 27.", "findings": [
            {"claim": "first plan", "citations": [{"meeting_id": mid, "line": 1, "quote": quote}]}]},
            request.question)
        assert not errors, errors
        return ResearchOutcome(report, 2, None)


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("STANDUP_ARCHIVE", str(tmp_path / "archive.db"))
    monkeypatch.setattr(di, "RawResearchEngine", FakeResearchEngine)
    monkeypatch.setattr(di.paths, "trace_dir", lambda: tmp_path / "traces")
    return tmp_path


def test_archive_import_and_list(env, capsys):
    assert cli.main(["archive", "import", str(CORPUS), "--slug", "acme-standup",
                     "--title", "Acme Standup"]) == 0
    assert "7 meeting(s) archived" in capsys.readouterr().out
    assert cli.main(["archive", "list"]) == 0
    out = capsys.readouterr().out
    assert "acme-standup/2026-11-02 | Acme Standup" in out and "Maya" in out


def test_archive_import_rejects_bad_slug_and_empty_dir(env, capsys):
    assert cli.main(["archive", "import", str(CORPUS), "--slug", "Bad Slug"]) == 1
    (env / "empty").mkdir()
    assert cli.main(["archive", "import", str(env / "empty"), "--slug", "x"]) == 1
    assert "no YYYY-MM-DD" in capsys.readouterr().err


def test_ask_prints_cited_report(env, capsys):
    cli.main(["archive", "import", str(CORPUS), "--slug", "acme-standup"])
    capsys.readouterr()
    assert cli.main(["ask", "When was the launch planned?"]) == 0
    out = capsys.readouterr().out
    assert "Q: When was the launch planned?" in out
    assert "[acme-standup/2026-11-02 L1]" in out


def test_ask_json_and_empty_archive(env, capsys):
    assert cli.main(["ask", "anything?", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["no_record"] is True


def test_eval_research_runs_suite(env, capsys):
    suite = REPO / "evals" / "research" / "acme-suite.json"
    code = cli.main(["eval-research", "--suite", str(suite), "--only", "r06-no-record",
                     "--out", str(env / "results")])
    out = capsys.readouterr().out
    assert code == 0 and "r06-no-record" in out and "research" in out
    written = json.loads(next((env / "results").glob("*-research.json")).read_text())
    assert written["results"][0]["case_id"] == "r06-no-record"


def test_ingest_runs_archive_transcripts(tmp_path, monkeypatch):
    class Engine:
        def run(self, request, toolbox, validator, tracer):
            return AgentOutcome(None, 1, "model error: nope")

    monkeypatch.setitem(di.ENGINES, "raw", lambda model: Engine())
    make_run = di.ingest_run_factory(tmp_path / "meetings", "raw", None, tmp_path / "traces",
                                     archive_path=tmp_path / "archive.db")
    make_run("acme-standup").execute(AgentRequest("Maya: hello there", date(2026, 11, 2)))
    assert [m.id for m in di.list_archived(tmp_path / "archive.db")] == ["acme-standup/2026-11-02"]
