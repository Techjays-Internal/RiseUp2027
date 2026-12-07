import json
from pathlib import Path

import pytest

from standup_copilot.domain.repositories.research_engine import ResearchEngine, ResearchOutcome
from standup_copilot.presentation import cli, di

CORPUS = Path(__file__).resolve().parents[2] / "examples" / "meetings" / "acme-standup"


class FakeBriefEngine(ResearchEngine):
    """Flags the launch slip from the first two archived meetings' line 1."""
    def __init__(self, *args, **kw):
        pass

    def run(self, request, toolbox, validator, tracer):
        meetings = json.loads(toolbox.execute("list_meetings", {}))["meetings"]
        cites = []
        for m in meetings[:2]:
            line = json.loads(toolbox.execute(
                "read_meeting", {"meeting_id": m["meeting_id"], "start": 1, "end": 1}))
            cites.append({"meeting_id": m["meeting_id"], "line": 1,
                          "quote": line["lines"][0]["text"][:15]})
        report, errors = validator.validate({
            "answer": "One slip.", "open_questions": ["Is Dec 11 real?"],
            "findings": [{"kind": "slipped_date", "claim": "Launch moved",
                          "citations": cites}]}, request.question)
        assert not errors, errors
        return ResearchOutcome(report, 2, None)


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("STANDUP_ARCHIVE", str(tmp_path / "archive.db"))
    monkeypatch.setattr(di, "RawResearchEngine", FakeBriefEngine)
    monkeypatch.setattr(di.paths, "trace_dir", lambda: tmp_path / "traces")
    cli.main(["archive", "import", str(CORPUS), "--slug", "acme-standup"])
    return tmp_path


def test_brief_prints_flags(env, capsys):
    capsys.readouterr()
    assert cli.main(["brief", "acme-standup", "--date", "2026-11-21"]) == 0
    out = capsys.readouterr().out
    assert "Pre-standup brief: acme-standup, 2026-11-21" in out
    assert "[Slipped date] Launch moved" in out
    assert "[acme-standup/2026-11-03 L1]" in out
    assert "Ask at the standup:" in out and "Is Dec 11 real?" in out


def test_brief_json(env, capsys):
    capsys.readouterr()
    assert cli.main(["brief", "acme-standup", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["findings"][0]["kind"] == "slipped_date"
