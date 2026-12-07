import json
from datetime import date

import pytest

from standup_copilot.domain.entities.extraction import ExtractedItem, Extraction
from standup_copilot.domain.repositories.agent_engine import AgentEngine, AgentOutcome
from standup_copilot.presentation import cli, di

MEETING = date(2026, 12, 1)
TRANSCRIPT = "Maya: I will write the release notes by Friday."


class FakeEngine(AgentEngine):
    def __init__(self, outcome: AgentOutcome) -> None:
        self.outcome = outcome

    def run(self, request, toolbox, validator, tracer):
        tracer.log("model", "fake", None, None, tokens_in=12, tokens_out=4, latency_ms=5)
        return self.outcome


def _extraction(**kw) -> Extraction:
    item = dict(type="action", summary="Write the release notes", owner="Maya",
                due_date="2026-12-04", source_quote="write the release notes",
                status="new")
    item.update(kw)
    return Extraction(meeting_date=MEETING, items=[ExtractedItem(**item)])


@pytest.fixture
def workdir(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "t.txt").write_text(TRANSCRIPT)
    return tmp_path


def _use_engine(monkeypatch, outcome: AgentOutcome) -> None:
    """Fake the default engine (langgraph), so tests omit --engine."""
    monkeypatch.setitem(di.ENGINES, "langgraph", lambda model: FakeEngine(outcome))


def test_cli_run_with_fake_engine(workdir, monkeypatch, capsys):
    _use_engine(monkeypatch, AgentOutcome(_extraction(), steps=2, error=None))

    code = cli.main(["run", "t.txt", "--date", "2026-12-01", "--db", "t.db"])

    out = capsys.readouterr().out
    assert code == 0
    assert '"inserted"' in out
    assert "Write the release notes" in out
    assert "tokens_in" in out
    traces = list((workdir / "traces").glob("*-langgraph.jsonl"))
    assert len(traces) == 1 and str(traces[0].name) in out


def test_cli_run_error_exit_1(workdir, monkeypatch, capsys):
    _use_engine(monkeypatch, AgentOutcome(None, steps=1, error="model unavailable: boom"))

    code = cli.main(["run", "t.txt", "--date", "2026-12-01", "--db", "t.db"])

    captured = capsys.readouterr()
    assert code == 1
    assert "error: model unavailable: boom" in captured.err
    assert list((workdir / "traces").glob("*.jsonl"))


def test_cli_run_missing_transcript_exit_1(workdir, monkeypatch, capsys):
    _use_engine(monkeypatch, AgentOutcome(_extraction(), steps=1, error=None))

    code = cli.main(["run", "nope.txt", "--date", "2026-12-01", "--db", "t.db"])

    assert code == 1
    assert capsys.readouterr().err.startswith("error:")


@pytest.mark.parametrize("command", ["run", "eval"])
def test_cli_default_engine_is_langgraph(command):
    argv = ["run", "t.txt", "--date", "2026-12-01"] if command == "run" else ["eval"]
    assert cli._parser().parse_args(argv).engine == "langgraph"


@pytest.mark.parametrize("argv", [
    ["run", "t.txt", "--date", "2026-12-01", "--db", "t.db", "--engine", "nope"],
    ["eval", "--engine", "nope"],
])
def test_cli_unknown_engine_rejected_by_argparse(workdir, capsys, argv):
    with pytest.raises(SystemExit) as exc:
        cli.main(argv)

    err = capsys.readouterr().err
    assert exc.value.code == 2
    assert "invalid choice" in err and "nope" in err
    assert "langgraph" in err and "raw" in err


def test_cli_run_with_seed_then_tracker_list_open(workdir, monkeypatch, capsys):
    seed = [
        {"id": 1, "type": "blocker", "summary": "Staging is down", "owner": "Omar",
         "due_date": None, "state": "open", "first_seen": "2026-11-30",
         "last_seen": "2026-11-30", "source_quote": "staging is down",
         "meeting_date": "2026-11-30"},
        {"id": 2, "type": "decision", "summary": "Ship weekly", "owner": "unknown",
         "due_date": None, "state": "resolved", "first_seen": "2026-11-30",
         "last_seen": "2026-11-30", "source_quote": "ship weekly",
         "meeting_date": "2026-11-30"},
    ]
    (workdir / "seed.json").write_text(json.dumps(seed))
    _use_engine(monkeypatch, AgentOutcome(_extraction(), steps=1, error=None))

    code = cli.main(["run", "t.txt", "--date", "2026-12-01", "--db", "t.db",
                     "--seed", "seed.json"])
    assert code == 0
    assert "seeded 2 items" in capsys.readouterr().out

    assert cli.main(["tracker", "list", "--db", "t.db"]) == 0
    out = capsys.readouterr().out
    assert "#1 [blocker/open] Staging is down" in out
    assert "#2 [decision/resolved] Ship weekly" in out

    assert cli.main(["tracker", "list", "--open", "--db", "t.db"]) == 0
    out = capsys.readouterr().out
    assert "Staging is down" in out and "Ship weekly" not in out


def test_cli_tracker_list_open(workdir, monkeypatch, capsys):
    from standup_copilot.domain.entities.tracker_item import TrackerItem

    _use_engine(monkeypatch, AgentOutcome(None, steps=0, error="unused"))
    _, repo = di.build_process_transcript(workdir / "t.db", "raw", None, workdir / "traces")
    common = dict(first_seen=MEETING, last_seen=MEETING, meeting_date=MEETING)
    repo.seed([
        TrackerItem(id=1, type="blocker", summary="Staging is down", owner="Omar",
                    state="open", source_quote="staging is down", **common),
        TrackerItem(id=2, type="decision", summary="Ship weekly", owner="unknown",
                    state="resolved", source_quote="ship weekly", **common),
    ])

    assert cli.main(["tracker", "list", "--open", "--db", "t.db"]) == 0
    out = capsys.readouterr().out
    assert "Staging is down" in out and "Ship weekly" not in out

    assert cli.main(["tracker", "list", "--db", "t.db"]) == 0
    out = capsys.readouterr().out
    assert "Staging is down" in out and "Ship weekly" in out


def test_di_rejects_unknown_tool_mode(monkeypatch):
    monkeypatch.setenv("TOOL_MODE", "bogus")
    with pytest.raises(ValueError, match="native.*text"):
        di.ENGINES["raw"](None)


def test_cli_unknown_tool_mode_exit_1(workdir, monkeypatch, capsys):
    monkeypatch.setenv("TOOL_MODE", "bogus")

    def no_network(*args, **kwargs):
        raise AssertionError("network")

    monkeypatch.setattr(di, "make_openai_client", no_network)

    code = cli.main(["run", "t.txt", "--date", "2026-12-01", "--db", "t.db",
                     "--engine", "raw"])  # TOOL_MODE applies to the raw engine only

    err = capsys.readouterr().err
    assert code == 1
    assert "error:" in err and "bogus" in err and "native" in err and "text" in err


def test_di_rejects_unknown_engine_and_lists_valid():
    with pytest.raises(ValueError, match="unknown engine 'nope'.*langgraph.*raw"):
        di.build_eval_suite("nope", None)
