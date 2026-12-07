"""The runner picks the loop named by AGENT_LOOP and returns its trace."""
import pytest

from incident_agent import runner
from incident_agent.llm import ConfigError, load_config
from tests.test_loop import FakeClient, incident, reply  # noqa: F401  (incident is a fixture)


def test_raw_loop_trace_says_it_came_from_the_raw_loop(incident, monkeypatch):
    client = FakeClient([reply(content='## Summary\nAll fine.')])
    monkeypatch.setattr(runner, 'make_client', lambda config: client)
    trace = runner.run_investigation(load_config({}), 'raw', incident)

    assert trace.loop == 'raw'
    assert trace.report.startswith('## Summary')
    assert trace.backend == 'subapi'


def test_runner_rejects_an_unknown_loop(incident):
    with pytest.raises(ConfigError, match='AGENT_LOOP'):
        runner.run_investigation(load_config({}), 'langgraph', incident)


def test_runner_passes_history(incident, monkeypatch):
    from incident_agent import agent, loop
    seen = {}
    monkeypatch.setattr(agent, 'investigate', lambda *a, **k: seen.setdefault('pydantic', k))
    monkeypatch.setattr(loop, 'investigate', lambda *a, **k: seen.setdefault('raw', k))
    monkeypatch.setattr(runner, 'make_client', lambda config: None)
    runner.run_investigation(load_config({}), 'pydantic', incident, report='q?', history='[]')
    runner.run_investigation(load_config({}), 'raw', incident, report='q?', history='[]')
    assert seen['pydantic']['history'] == '[]' and seen['raw']['history'] == '[]'
