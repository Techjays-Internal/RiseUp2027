"""Durability across a restart: the scheduler's job log and the elder's week live in SQLite;
the simulation routing deliberately resets to the live thread."""

import importlib
import os
from datetime import datetime, timedelta

import pytest

from sukhamano import runtime, scheduler

CFG = {"check_in": "08:00", "evening": "20:00", "silence_after": timedelta(minutes=60)}


def at(h, m=0):
    return datetime(2026, 12, 5, h, m)


@pytest.fixture
def fake_run(monkeypatch):
    ran = []
    monkeypatch.setattr(runtime, "run", lambda event, thread: ran.append((event["kind"], thread)))
    monkeypatch.setattr(runtime, "replied_today", lambda: False)
    monkeypatch.setattr(scheduler, "config", lambda: CFG)
    monkeypatch.setattr(runtime, "_sim_thread", runtime.LIVE_THREAD)  # other tests leave a sim set
    return ran


def test_restart_in_the_window_does_not_repeat_a_job(tmp_path, fake_run):
    db = str(tmp_path / "sukhamano.db")
    assert scheduler.tick(at(8, 0), scheduler.JobLog(db)) == ["check_in"]
    restarted = scheduler.JobLog(db)  # new process: fresh object, fresh connection, same file
    assert scheduler.tick(at(8, 5), restarted) == []
    assert scheduler.tick(at(9, 1), restarted) == ["silence"]  # the log knows check-in ran
    assert scheduler.tick(at(9, 2), scheduler.JobLog(db)) == []
    assert fake_run == [("check_in", "live"), ("silence", "live")]


def test_job_log_records_day_job_thread_and_time(tmp_path, fake_run):
    db = str(tmp_path / "sukhamano.db")
    scheduler.tick(at(8, 0), scheduler.JobLog(db))
    rows = scheduler.JobLog(db)._conn.execute("SELECT * FROM scheduler_runs").fetchall()
    assert rows == [("2026-12-05", "check_in", "live", "2026-12-05T08:00:00")]


def test_a_run_that_fails_before_it_is_recorded_runs_again(tmp_path, fake_run, monkeypatch):
    """At-least-once: a run that fails before its record is tried again (after RETRY_AFTER), never
    dropped. A real process kill is covered by test_real_process_restart_repeats_a_crashed_job_once."""
    db = str(tmp_path / "sukhamano.db")

    def crash(event, thread):
        raise RuntimeError("send failed mid-run")

    monkeypatch.setattr(runtime, "run", crash)
    assert scheduler.tick(at(8, 0), scheduler.JobLog(db)) == []  # failed, recorded as an attempt
    monkeypatch.setattr(runtime, "run", lambda event, thread: fake_run.append((event["kind"], thread)))
    assert scheduler.tick(at(8, 1), scheduler.JobLog(db)) == []  # waits before the next try
    assert scheduler.tick(at(8, 5), scheduler.JobLog(db)) == ["check_in"]


@pytest.fixture
def restart(tmp_path, monkeypatch):
    """Re-import runtime on a temp database, as a new process would; put it back afterwards."""
    previous = os.environ["SUKHAMANO_DB"]
    monkeypatch.setenv("SUKHAMANO_DB", str(tmp_path / "sukhamano.db"))
    yield lambda: importlib.reload(runtime)
    monkeypatch.setenv("SUKHAMANO_DB", previous)
    importlib.reload(runtime)


def test_elders_week_survives_a_restart_and_routing_resets_to_live(restart, monkeypatch, tmp_path):
    from sukhamano import graph

    monkeypatch.setattr(graph.whatsapp, "send", lambda *a, **k: None)
    rt = restart()
    assert rt.DB_PATH == str(tmp_path / "sukhamano.db")
    rt.run({"kind": "check_in", "text": "", "day": 1}, "sim-before")
    rt.run({"kind": "button", "text": "taken", "day": 1}, "sim-before")
    rt._sim_thread = "sim-before"  # a /simulate was routing replies to its thread
    assert rt.elder_thread() == "sim-before"

    rt = restart()
    assert rt.elder_thread() == rt.LIVE_THREAD  # deliberately back to live after a restart
    history = rt.agent.get_state({"configurable": {"thread_id": "sim-before"}}).values["history"]
    assert [(d["day"], d["dose"]) for d in history] == [(1, "taken")]


def test_failing_job_is_retried_a_few_times_then_given_up(monkeypatch, tmp_path):
    from datetime import datetime, timedelta

    from sukhamano import runtime, scheduler

    jobs = scheduler.JobLog(str(tmp_path / "jobs.db"))
    attempts = []

    def boom(event, thread):
        attempts.append(event["kind"])
        raise ConnectionError("WhatsApp down")

    monkeypatch.setattr(runtime, "run", boom)
    monkeypatch.setattr(runtime, "replied_today", lambda: False)
    monkeypatch.setattr(scheduler, "config", lambda: {"check_in": "08:00", "evening": "20:00",
                                                     "silence_after": timedelta(minutes=60)})
    t = datetime(2026, 12, 11, 8, 0)
    for minute in range(0, 60, 1):  # a tick every minute for an hour
        assert scheduler.tick(t + timedelta(minutes=minute), jobs) == []
    assert attempts == ["check_in"] * scheduler.MAX_ATTEMPTS  # minutes 0, 5, 10, then gave up
    assert jobs.failed("2026-12-11", "check_in")[0] == scheduler.MAX_ATTEMPTS


def test_real_process_restart_repeats_a_crashed_job_once(tmp_path):
    """Separate OS processes on one SQLite file: process 1 dies mid-job (before the record),
    process 2 runs it again (at-least-once), process 3 does not repeat it."""
    import os
    import subprocess
    import sys
    import textwrap

    script = tmp_path / "proc.py"
    script.write_text(textwrap.dedent('''
        import os, sys
        from datetime import datetime, timedelta
        from sukhamano import runtime, scheduler
        log = sys.argv[2]
        def fake_run(event, thread):
            open(log, "a").write(event["kind"] + "\\n")
            if os.environ.get("CRASH") == "1":
                os._exit(1)  # killed between the send and the record
        runtime.run = fake_run
        runtime.replied_today = lambda: True
        scheduler.config = lambda: {"check_in": "08:00", "evening": "20:00",
                                    "silence_after": timedelta(minutes=60)}
        scheduler.tick(datetime(2026, 12, 11, 8, 1), scheduler.JobLog(sys.argv[1]))
    '''))
    db, log = str(tmp_path / "s.db"), str(tmp_path / "sent.log")
    env = {**os.environ, "SUKHAMANO_DB": str(tmp_path / "agent.db"), "SUKHAMANO_TRACE_FILE": str(tmp_path / "t.jsonl"),
           "WHATSAPP_TOKEN": "", "LLM_BASE_URL": ""}
    codes = [subprocess.run([sys.executable, str(script), db, log], env={**env, "CRASH": c},
                            capture_output=True).returncode for c in ("1", "0", "0")]
    assert codes == [1, 0, 0]
    assert open(log).read().split() == ["check_in", "check_in"]  # repeated once after the crash, then never
