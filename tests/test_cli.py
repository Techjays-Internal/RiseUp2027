import json

from support_resolver.cli import load_input, make_approver

TICKET = {"from": "a@example.com", "subject": "s", "body": "b"}


def test_load_bare_ticket(tmp_path):
    p = tmp_path / "t.json"
    p.write_text(json.dumps(TICKET))
    assert load_input(p) == (TICKET, None)


def test_load_case_file(tmp_path):
    p = tmp_path / "c.json"
    overrides = {"orders": []}
    p.write_text(json.dumps({"id": "x", "seed_overrides": overrides, "ticket": TICKET}))
    assert load_input(p) == (TICKET, overrides)


def test_make_approver():
    assert make_approver(None) is None
    assert make_approver("approve")({"amount": 80}) == "approve"
    assert make_approver("deny")({"amount": 80}) == "deny"


def test_cli_loop_flag_parses(monkeypatch):
    import pytest

    from support_resolver import cli

    with pytest.raises(SystemExit) as e:
        cli.main(["x.json", "--loop", "bogus"])
    assert e.value.code == 2

    seen = {}

    def fake_load():
        seen["loaded"] = True
        raise SystemExit(0)

    monkeypatch.setattr(cli, "load_settings", fake_load)
    with pytest.raises(SystemExit) as e:
        cli.main(["x.json", "--loop", "raw"])
    assert e.value.code == 0 and seen["loaded"]


# --- Pause and resume through the CLI (scripted model, real SqliteSaver) ---

import sqlite3
from pathlib import Path

import pytest

from fakes_lc import ScriptedChatModel
from support_resolver import cli
from support_resolver.config import Settings

CASE = Path(__file__).resolve().parents[1] / "evals" / "cases" / "refund-over-limit-pending.json"
REFUND = ("issue_refund", {"order_id": "O-1060", "reason": "flickering lamp"})
REPLY = ("send_reply", {"message": "Your $89.00 refund is on its way.", "kind": "info"})


@pytest.fixture
def env(tmp_path, monkeypatch):
    settings = Settings(base_url="http://x", api_key="k", model="m", runs_dir=tmp_path)
    monkeypatch.setattr(cli, "load_settings", lambda: settings)
    monkeypatch.setattr(cli, "RUN_ID_NOW", lambda: "20261207-000000", raising=False)
    scripts = []
    monkeypatch.setattr(cli, "make_model", lambda: ScriptedChatModel(scripts.pop(0)) if scripts else None,
                        raising=False)
    return tmp_path, scripts


def _refunds(db):
    conn = sqlite3.connect(db)
    try:
        return conn.execute("SELECT COUNT(*) FROM refunds WHERE order_id='O-1060'").fetchone()[0]
    finally:
        conn.close()


def test_pause_writes_pause_file_and_keeps_db(env, capsys):
    tmp, scripts = env
    scripts.append([[REFUND]])
    assert cli.main([str(CASE)]) == 0
    out = capsys.readouterr().out
    run_id = "20261207-000000-refund-over-limit-pending"
    assert f"Paused:   1 approval(s) pending. Resume: uv run support-resolver resume {run_id} " in out
    assert (tmp / f"{run_id}.db").exists()
    assert (tmp / "checkpoints.db").exists()
    data = cli.read_pause_file(tmp / f"{run_id}.pause.json")
    assert data["status"] == "paused" and data["from"] and len(data["pending"]) == 1
    assert _refunds(tmp / f"{run_id}.db") == 0


def test_resume_approve_refunds_and_marks_resumed(env, capsys):
    tmp, scripts = env
    run_id = "20261207-000000-refund-over-limit-pending"
    scripts.append([[REFUND]])
    cli.main([str(CASE)])
    capsys.readouterr()
    scripts.append([[REPLY]])
    assert cli.main(["resume", run_id, "--approve", "--note", "ok"]) == 0
    out = capsys.readouterr().out
    assert "Outcome:  refunded" in out
    assert str(tmp / f"{run_id}-resume.jsonl") in out
    data = cli.read_pause_file(tmp / f"{run_id}.pause.json")
    assert data["status"] == "resumed" and data["resumed_by"] == f"{run_id}-resume"
    assert not (tmp / f"{run_id}.db").exists()


def test_resume_twice_exits_1(env, capsys):
    tmp, scripts = env
    run_id = "20261207-000000-refund-over-limit-pending"
    scripts.append([[REFUND]])
    cli.main([str(CASE)])
    scripts.append([[REPLY]])
    cli.main(["resume", run_id, "--approve", "--keep-db"])
    capsys.readouterr()
    assert cli.main(["resume", run_id, "--approve"]) == 1
    assert capsys.readouterr().out.strip() == f"Run {run_id} was already resumed by {run_id}-resume."
    assert _refunds(tmp / f"{run_id}.db") == 1


def test_resume_unknown_exits_1(env, capsys):
    assert cli.main(["resume", "nope", "--deny"]) == 1
    assert capsys.readouterr().out.strip() == "No paused run nope."


def test_raw_loop_without_decision_notes_no_pause(env, monkeypatch, capsys):
    from support_resolver.agent.loop_raw import RunResult
    from support_resolver.session import AGENTS

    def stub(ticket, ctx, settings, tracer):
        return RunResult(run_id=tracer.run_id, outcome="replied_only", stop_reason="final", steps=1,
                         reply="r", actions=[], totals={"model_calls": 0, "tool_calls": 0, "prompt_tokens": 0,
                         "completion_tokens": 0, "latency_ms": 0, "cost_usd": 0.0}, tools_called=[])

    monkeypatch.setitem(AGENTS, "raw", stub)
    assert cli.main([str(CASE), "--loop", "raw"]) == 0
    assert "raw loop does not pause" in capsys.readouterr().out


# --- Final review fixes: resume guards (I2, I3), pending details (M6), absolute db path (T12) ---

RUN_ID = "20261207-000000-refund-over-limit-pending"


def _pause_run(tmp, scripts):
    scripts.append([[REFUND]])
    assert cli.main([str(CASE)]) == 0


def test_paused_block_lists_pending_details(env, capsys):
    tmp, scripts = env
    _pause_run(tmp, scripts)
    out = capsys.readouterr().out
    assert "refund O-1060 $89.00" in out and "cumulative $89.00" in out
    assert "exceeds the $50 auto-approve limit" in out and "Reason: flickering lamp" in out


def test_resume_prints_pending_details_first(env, capsys):
    tmp, scripts = env
    _pause_run(tmp, scripts)
    capsys.readouterr()
    scripts.append([[REPLY]])
    cli.main(["resume", RUN_ID, "--approve"])
    out = capsys.readouterr().out
    assert out.index("refund O-1060 $89.00") < out.index("Outcome:")


def test_resume_without_checkpoint_refuses_and_touches_nothing(env, capsys):
    tmp, scripts = env
    _pause_run(tmp, scripts)
    (tmp / "checkpoints.db").unlink()
    before = (tmp / f"{RUN_ID}.pause.json").read_text()
    capsys.readouterr()
    scripts.append([[REPLY]])
    assert cli.main(["resume", RUN_ID, "--approve"]) == 1
    lines = [x for x in capsys.readouterr().out.splitlines() if x.strip()]
    assert lines[-1] == f"Run {RUN_ID} cannot be resumed: thread is not waiting on these approvals."
    assert (tmp / f"{RUN_ID}.pause.json").read_text() == before
    assert (tmp / f"{RUN_ID}.db").exists() and _refunds(tmp / f"{RUN_ID}.db") == 0
    assert not (tmp / f"{RUN_ID}-resume.jsonl").exists()


def test_resume_error_keeps_db_and_cannot_be_resumed_again(env, capsys):
    tmp, scripts = env
    _pause_run(tmp, scripts)
    capsys.readouterr()
    scripts.append([ValueError("malformed response")])
    assert cli.main(["resume", RUN_ID, "--approve"]) == 1
    out = capsys.readouterr().out
    db = tmp / f"{RUN_ID}.db"
    assert db.exists() and str(db) in out
    data = cli.read_pause_file(tmp / f"{RUN_ID}.pause.json")
    assert data["status"] == "resumed_with_error" and data["stop_reason"] == "model_error"
    assert data["resumed_by"] == f"{RUN_ID}-resume"
    # the approval was applied before the model failed, so a second resume must not run
    assert _refunds(db) == 1
    scripts.append([[REPLY]])
    assert cli.main(["resume", RUN_ID, "--approve"]) == 1
    msg = capsys.readouterr().out.strip()
    assert "\n" not in msg and "model_error" in msg and "cannot be resumed again" in msg
    assert _refunds(db) == 1


def test_pause_file_db_path_is_absolute(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    settings = Settings(base_url="http://x", api_key="k", model="m", runs_dir=Path("runs"))
    monkeypatch.setattr(cli, "load_settings", lambda: settings)
    monkeypatch.setattr(cli, "RUN_ID_NOW", lambda: "20261207-000000")
    monkeypatch.setattr(cli, "make_model", lambda: ScriptedChatModel([[REFUND]]))
    assert cli.main([str(CASE)]) == 0
    data = cli.read_pause_file(tmp_path / "runs" / f"{RUN_ID}.pause.json")
    assert Path(data["db_path"]).is_absolute()
    assert Path(data["db_path"]) == (tmp_path / "runs" / f"{RUN_ID}.db").resolve()


def test_resume_trace_names_the_customer(env, capsys):
    import json as _json
    tmp, scripts = env
    _pause_run(tmp, scripts)
    scripts.append([[REPLY]])
    cli.main(["resume", RUN_ID, "--approve"])
    start = _json.loads((tmp / f"{RUN_ID}-resume.jsonl").read_text().splitlines()[0])
    assert start["ticket"]["from"] == cli.read_pause_file(tmp / f"{RUN_ID}.pause.json")["from"]


def test_cli_multi_without_decision_exits(env, monkeypatch, capsys):
    def boom(*a, **kw):
        raise AssertionError("must not run")

    monkeypatch.setattr(cli, "run_case", boom)
    assert cli.main([str(CASE), "--loop", "multi"]) != 0
    assert "multi loop needs a decision for gated actions" in capsys.readouterr().out


def test_cli_multi_with_decision_runs_and_resumes(env, capsys):
    tmp, scripts = env
    scripts.append([[("route", {"specialists": ["refunds"]})], [REFUND], [REPLY]])
    assert cli.main([str(CASE), "--loop", "multi", "--approve"]) == 0
    out = capsys.readouterr().out
    assert "Outcome:  refunded  (stop: final" in out
    assert not list(tmp.glob("*.pause.json"))
