import types

from bank import main, tools
from bank.agents_def import build_triage


def test_tools_move_money():
    tools.ACCOUNTS.update({"acc-1": 100.0, "acc-2": 0.0})
    assert tools.get_balance("acc-1") == "100.00"
    assert "transferred" in tools.transfer_funds("acc-1", "acc-2", 30)
    assert tools.get_balance("acc-2") == "30.00"
    assert tools.transfer_funds("acc-1", "acc-2", 500) == "insufficient funds"


def test_triage_hands_off_to_payments():
    triage = build_triage()
    assert [a.name for a in triage.handoffs] == ["Payments"]
    assert len(triage.handoffs[0].tools) == 2


def test_run_passes_group_id(monkeypatch):
    seen = {}

    def fake(agent, text, **kw):
        seen["agent"], seen["cfg"] = agent, kw["run_config"]
        return types.SimpleNamespace(final_output="done")

    monkeypatch.setattr(main.Runner, "run_sync", fake)
    assert main.run("hi", group_id="g-1") == "done"
    assert seen["cfg"].group_id == "g-1"
    assert seen["agent"].name == "Triage"
