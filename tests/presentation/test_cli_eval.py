import json
from datetime import date

import pytest

from standup_copilot.domain.entities.extraction import ExtractedItem, Extraction
from standup_copilot.domain.repositories.agent_engine import AgentEngine, AgentOutcome
from standup_copilot.presentation import cli, di

MEETING = date(2026, 12, 1)


class FakeEngine(AgentEngine):
    """Maya's action for every transcript; an 'ERR' transcript fails the run."""

    def __init__(self):
        self.built = 0

    def run(self, request, toolbox, validator, tracer):
        tracer.log("model", "fake", None, None, tokens_in=12, tokens_out=4, latency_ms=5)
        if "ERR" in request.transcript:
            return AgentOutcome(None, steps=1, error="model unavailable: boom")
        item = ExtractedItem(type="action", summary="Write the release notes",
                             owner="Maya", due_date=None,
                             source_quote="write the release notes", status="new")
        return AgentOutcome(Extraction(meeting_date=MEETING, items=[item]), steps=2, error=None)


def _case(root, cid, owner, transcript="Maya: I will write the release notes"):
    d = root / cid
    d.mkdir(parents=True)
    (d / "transcript.txt").write_text(transcript)
    (d / "expected.json").write_text(json.dumps({
        "id": cid, "meeting_date": "2026-12-01",
        "items": [{"type": "action", "owner": owner, "summary_keywords": ["release"]}],
    }))


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    engines = []

    def factory(model):
        engines.append(FakeEngine())
        return engines[-1]

    monkeypatch.setitem(di.ENGINES, "langgraph", factory)  # the default engine
    return tmp_path, engines


def test_cli_eval_prints_table_and_writes_json(env, capsys):
    root, engines = env
    _case(root / "cases", "c01-pass", "Maya")
    _case(root / "cases", "c02-fail", "Omar")

    code = cli.main(["eval", "--cases", "cases", "--out", "out/results", "--model", "m1"])

    cap = capsys.readouterr()
    print(cap.out)
    print(cap.err)
    assert code == 0
    assert "pass 1/2" in cap.out and "fail 1" in cap.out and "error 0" in cap.out
    assert "c01-pass" in cap.out and "c02-fail" in cap.out and "missing:" in cap.out
    assert "[1/2] c01-pass" in cap.err and "[2/2] c02-fail" in cap.err
    assert len(engines) == 1  # engine built once per suite
    files = list((root / "out" / "results").glob("*-langgraph.json"))
    assert len(files) == 1
    data = json.loads(files[0].read_text())
    assert data["engine"] == "langgraph" and data["model"] == "m1"
    assert (data["passed"], data["failed"], data["errored"]) == (1, 1, 0)
    assert data["pass_rate"] == 0.5
    assert "started_at" in data and "finished_at" in data
    assert [r["case_id"] for r in data["results"]] == ["c01-pass", "c02-fail"]
    assert data["results"][1]["reasons"][0].startswith("missing:")
    assert data["results"][0]["tokens_in"] == 12
    for r in data["results"]:
        assert r["trace_location"]
        assert (root / r["trace_location"]).exists()
    assert len(list((root / "data_store" / "evals").glob("langgraph-*.db"))) == 2


def test_cli_eval_second_run_does_not_overwrite(env):
    root, _ = env
    _case(root / "cases", "c01", "Maya")
    for _ in range(2):
        assert cli.main(["eval", "--cases", "cases", "--out", "res"]) == 0
    assert len(list((root / "res").glob("*.json"))) == 2


def test_cli_eval_exit_1_on_error_case(env, capsys):
    root, _ = env
    _case(root / "cases", "c01", "Maya")
    _case(root / "cases", "c02-err", "Maya", transcript="ERR")

    code = cli.main(["eval", "--cases", "cases", "--out", "res"])

    out = capsys.readouterr().out
    assert code == 1
    assert "error 1" in out and "pass 1/2" in out
    assert list((root / "res").glob("*.json"))  # results still written


def test_cli_eval_only_and_setup_errors(env, capsys):
    root, _ = env
    _case(root / "cases", "c01", "Maya")
    _case(root / "cases", "c02", "Omar")

    assert cli.main(["eval", "--cases", "cases", "--out", "res", "--only", "c01"]) == 0
    assert "pass 1/1" in capsys.readouterr().out

    assert cli.main(["eval", "--cases", "missing", "--out", "res"]) == 1
    assert capsys.readouterr().err.startswith("error:")


def test_cli_eval_error_case_reports_trace_location(env):
    root, _ = env
    _case(root / "cases", "c01-err", "Maya", transcript="ERR")
    cli.main(["eval", "--cases", "cases", "--out", "res"])
    data = json.loads(next((root / "res").glob("*.json")).read_text())
    assert data["results"][0]["verdict"] == "error"
    assert data["results"][0]["trace_location"]


def test_cli_eval_empty_suite_exit_1(env, capsys):
    root, _ = env
    (root / "cases").mkdir()
    assert cli.main(["eval", "--cases", "cases", "--out", "res"]) == 1
    assert "error: no eval cases found in cases" in capsys.readouterr().err
    assert not (root / "res").exists()
