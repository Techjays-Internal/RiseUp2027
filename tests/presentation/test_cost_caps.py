import pytest

from standup_copilot.presentation import di


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    monkeypatch.setattr(di, "load_dotenv", lambda *a, **k: None)
    for agent in di.DEFAULT_COST_CAPS:
        monkeypatch.delenv(di.cost_cap_setting(agent), raising=False)


def test_default_caps_sit_just_above_each_agents_most_expensive_real_run():
    assert di.DEFAULT_COST_CAPS == {"extraction": 0.40, "research": 0.40, "brief": 0.75}
    assert di.max_run_cost("extraction") == 0.40
    assert di.max_run_cost("brief") == 0.75


def test_each_cap_can_be_changed_or_turned_off(monkeypatch):
    monkeypatch.setenv("STANDUP_MAX_COST_RESEARCH_USD", "0.15")
    monkeypatch.setenv("STANDUP_MAX_COST_BRIEF_USD", "off")
    assert di.max_run_cost("research") == 0.15
    assert di.max_run_cost("brief") is None


def test_unknown_agent_is_a_bug():
    with pytest.raises(KeyError):
        di.max_run_cost("nope")


def test_engines_get_their_own_cap(monkeypatch):
    monkeypatch.setenv("STANDUP_MAX_COST_EXTRACTION_USD", "0.2")
    monkeypatch.setenv("STANDUP_MAX_COST_BRIEF_USD", "0.6")
    assert di._raw_engine(None)._max_cost_usd == 0.2
    assert di._langgraph_engine(None)._max_cost_usd == 0.2
    uc = di._research_use_case(object(), None, __import__("pathlib").Path("/tmp/x-traces"),
                               trace_name="brief")
    assert uc._engine._max_cost_usd == 0.6
