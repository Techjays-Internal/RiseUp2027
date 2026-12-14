from datetime import datetime, timedelta

from sukhamano import scheduler

CFG = {"check_in": "08:00", "evening": "20:00", "silence_after": timedelta(minutes=60)}


def at(h, m=0):
    return datetime(2026, 12, 5, h, m)


def test_check_in_runs_once_in_its_window():
    assert scheduler.due_jobs(at(7, 59), CFG, set(), False) == []
    assert scheduler.due_jobs(at(8, 0), CFG, set(), False) == ["check_in"]
    assert scheduler.due_jobs(at(8, 5), CFG, {"check_in"}, False) == []


def test_starting_late_does_not_send_good_morning():
    assert scheduler.due_jobs(at(12, 0), CFG, set(), False) == []


def test_follow_up_only_without_a_reply():
    assert scheduler.due_jobs(at(9, 0), CFG, {"check_in"}, False) == ["silence"]
    assert scheduler.due_jobs(at(9, 0), CFG, {"check_in"}, True) == []
    assert scheduler.due_jobs(at(9, 30), CFG, {"check_in", "silence"}, False) == []
    assert scheduler.due_jobs(at(9, 0), CFG, set(), False) == ["check_in"]  # late check-in, never a follow-up before it


def test_evening_summary():
    assert scheduler.due_jobs(at(20, 1), CFG, {"check_in", "silence"}, True) == ["evening"]
    assert scheduler.due_jobs(at(23, 30), CFG, set(), True) == []


def test_tick_runs_due_jobs_once_per_day(monkeypatch, tmp_path):
    from sukhamano import runtime

    ran = []
    monkeypatch.setattr(runtime, "run", lambda event, thread: ran.append(event["kind"]))
    monkeypatch.setattr(runtime, "replied_today", lambda: False)
    monkeypatch.setattr(scheduler, "config", lambda: CFG)
    done = scheduler.JobLog(str(tmp_path / "jobs.db"))
    assert scheduler.tick(at(8, 0), done) == ["check_in"]
    assert scheduler.tick(at(8, 30), done) == []
    assert scheduler.tick(at(9, 1), done) == ["silence"]
    assert scheduler.tick(at(20, 0), done) == ["evening"]
    assert ran == ["check_in", "silence", "evening"]
    assert scheduler.tick(datetime(2026, 12, 6, 8, 0), done) == ["check_in"]  # next day starts fresh


def test_replied_today_reads_the_elders_week(monkeypatch):
    from langgraph.checkpoint.memory import MemorySaver

    from sukhamano import graph, runtime

    monkeypatch.delenv("LLM_BASE_URL", raising=False)
    monkeypatch.setattr(graph.whatsapp, "send", lambda *a, **k: None)
    monkeypatch.setattr(runtime, "agent", graph.build(checkpointer=MemorySaver()))
    monkeypatch.setattr(runtime, "_sim_thread", "t-replied")
    assert runtime.replied_today() is False
    runtime.run({"kind": "check_in", "text": "", "day": runtime.today()}, "t-replied")
    assert runtime.replied_today() is False
    runtime.run({"kind": "button", "text": "taken", "day": runtime.today()}, "t-replied")
    assert runtime.replied_today() is True
