"""/simulate harness (D-111): each guard triggered once, with per-run demo overrides that never leak."""
import threading
from types import SimpleNamespace

from sukhamano import app, graph, llm, runtime, tools


def test_demo_overrides_are_per_context(monkeypatch):
    monkeypatch.delenv("SUKHAMANO_FAULT", raising=False)
    monkeypatch.delenv("SUKHAMANO_RUN_COST_CAP_USD", raising=False)
    assert tools._fault("get_day") is None and llm.run_cost_cap() == llm.DEFAULT_RUN_COST_CAP
    f, c = tools.DEMO_FAULT.set("tool_down"), llm.DEMO_COST_CAP.set(0.001)
    seen = []
    other = threading.Thread(target=lambda: seen.append((tools._fault("get_day"), llm.run_cost_cap())))
    other.start(); other.join()
    assert seen == [(None, llm.DEFAULT_RUN_COST_CAP)]  # a real message on another thread is untouched
    assert tools._fault("get_day") == "tool_down" and llm.run_cost_cap() == 0.001
    tools.DEMO_FAULT.reset(f); llm.DEMO_COST_CAP.reset(c)
    assert tools._fault("get_day") is None and llm.run_cost_cap() == llm.DEFAULT_RUN_COST_CAP


def test_demo_fault_works_even_with_a_whatsapp_token(monkeypatch):
    monkeypatch.setenv("WHATSAPP_TOKEN", "x")
    monkeypatch.setenv("SUKHAMANO_FAULT", "tool_down")
    assert tools._fault("get_day") is None  # env fault still blocked on a live number
    token = tools.DEMO_FAULT.set("inject")
    try:
        assert tools._fault("get_day") == "inject"
    finally:
        tools.DEMO_FAULT.reset(token)


def test_simulate_harness_command_routes(monkeypatch):
    monkeypatch.setenv("ELDER_PHONE", "91")
    monkeypatch.setenv("FAMILY_PHONE", "91")
    started = []
    monkeypatch.setattr(app.threading, "Thread", lambda target, daemon: type("T", (), {"start": lambda self: started.append(target)})())
    app.handle({"from": "91", "kind": "text", "text": "/simulate harness"})
    assert started == [app.simulate_harness]


def test_simulate_harness_runs_every_scenario(monkeypatch):
    monkeypatch.setenv("FAMILY_PHONE", "91")
    monkeypatch.setenv("ELDER_NAME", "Amma")
    monkeypatch.setenv("FAMILY_NAME", "Paresh")
    monkeypatch.delenv("SUKHAMANO_RUN_COST_CAP_USD", raising=False)
    sent, runs = [], []
    monkeypatch.setattr(runtime.whatsapp, "send", lambda to, text, buttons=None: sent.append(text))
    monkeypatch.setattr(runtime.time, "sleep", lambda s: None)

    def fake_run(event, thread):
        runs.append((event["kind"], tools.DEMO_FAULT.get(), llm.run_cost_cap(), set(graph.MUTED_ROLES)))
        return {"decision": "d", "reason": "r"}

    monkeypatch.setattr(runtime, "run", fake_run)
    monkeypatch.setattr(runtime, "agent", SimpleNamespace(get_state=lambda cfg: SimpleNamespace(values={})))
    thread = runtime.simulate_harness()

    assert thread.startswith("sim-harness-")
    week = [r for r in runs if r[3] == {"elder", "family"}]
    assert len(week) == sum(len(ev) for _, ev in runtime.WEEK)  # the week replays muted
    live = runs[len(week):]
    assert all(r[3] == set() for r in live) and graph.MUTED_ROLES == set()
    asked = [r for r in live if r[0] != "check_in"]
    assert [r[1] for r in asked] == [s[5] for s in runtime.HARNESS_SCENARIOS]
    assert [r[2] for r in asked] == [s[6] or llm.DEFAULT_RUN_COST_CAP for s in runtime.HARNESS_SCENARIOS]
    assert tools.DEMO_FAULT.get() is None and llm.DEMO_COST_CAP.get() is None  # reset after
    n = len(runtime.HARNESS_SCENARIOS) + 1
    assert sum(t.startswith(f"*") and f"/{n} · " in t for t in sent) == n
    assert sum(t.startswith("🛡️ *Harness:*") for t in sent) == n
    assert any("loop_detected" in t for t in sent)
    assert "❓ _Paresh asked:_ “Did Amma take her BP tablet on Thursday?”" in sent
    assert sent[-1].startswith("✅ *End of harness demo.*")
