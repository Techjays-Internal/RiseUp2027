"""Thursday guards: a cost cap per run and loop detection (exact repeats), in both loops (no network)."""
import json

from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart
from pydantic_ai.models.function import FunctionModel

from incident_agent import agent
from incident_agent.harness import ToolSettings, load_tool_settings
from incident_agent.llm import load_config
from incident_agent.loop import investigate
from tests.test_agent import scripted, tools_off
from tests.test_loop import FakeClient, incident, reply  # noqa: F401  (incident is a fixture)

CONFIG = load_config({})   # subapi / claude: $2 in, $10 out per 1M tokens
TENTH = (50_000, 0)        # $0.10 per call at Sonnet prices


# ---------------------------------------------------------------- cost cap

def test_load_max_cost():
    assert load_tool_settings({}).max_cost_usd == 0.50
    assert load_tool_settings({'MAX_COST_USD': '1.25'}).max_cost_usd == 1.25


def test_raw_cost_cap_forces_the_report(incident):
    client = FakeClient([reply(tool_calls=[('query_logs', {'contains': f'q{i}'})], tokens=TENTH) for i in range(3)]
                        + [reply(content='## Summary\nCapped.', tokens=TENTH)])
    trace = investigate(client, 'claude', incident, backend='subapi', tool_settings=ToolSettings(max_cost_usd=0.25))
    assert trace.stop_reason == 'cost_cap'
    assert trace.report == '## Summary\nCapped.'
    models = [s for s in trace.steps if s.kind == 'model']
    assert len(models) == 4 and models[-1].detail.get('finalise') is True
    assert client.requests[-1]['tool_choice'] == 'none'


def test_unknown_cost_never_trips_the_cap(incident):
    client = FakeClient([reply(tool_calls=[('query_logs', {'contains': f'q{i}'})], tokens=TENTH) for i in range(3)]
                        + [reply(content='## Summary\nDone.')])
    trace = investigate(client, 'mystery-model', incident, tool_settings=ToolSettings(max_cost_usd=0.0001))
    assert trace.cost_usd is None and trace.stop_reason == 'answered'


def test_follow_up_obeys_the_cost_cap(incident):
    first = investigate(FakeClient([reply(content='## Summary\nx')]), 'claude', incident, backend='subapi')
    client = FakeClient([reply(tool_calls=[('query_logs', {'contains': f'q{i}'})], tokens=TENTH) for i in range(3)]
                        + [reply(content='capped answer', tokens=TENTH)])
    trace = investigate(client, 'claude', incident, backend='subapi', report='q?', history=first.conversation,
                        tool_settings=ToolSettings(max_cost_usd=0.25))
    assert trace.stop_reason == 'cost_cap' and trace.report == 'capped answer'


def test_pydantic_cost_cap_forces_the_report(incident):
    def respond(messages, info):
        if tools_off(info):
            return ModelResponse(parts=[TextPart('## Summary\nCapped.')])
        return ModelResponse(parts=[ToolCallPart('query_logs', {'contains': f'q{len(messages)}'})])
    trace = agent.investigate(CONFIG, incident, model=FunctionModel(respond),
                              tool_settings=ToolSettings(max_cost_usd=0.000001))
    assert trace.stop_reason == 'cost_cap'
    assert trace.report == '## Summary\nCapped.'
    models = [s for s in trace.steps if s.kind == 'model']
    assert len(models) == 2 and models[-1].detail.get('finalise') is True


# ---------------------------------------------------------------- loop detection

def test_raw_repeat_is_warned_then_stopped(incident):
    same = ('query_logs', {'contains': 'broker'})
    client = FakeClient([reply(tool_calls=[same]), reply(tool_calls=[same]), reply(tool_calls=[same]),
                         reply(content='## Summary\nStopped.')])
    trace = investigate(client, 'fake-model', incident)
    tools = [s.detail for s in trace.steps if s.kind == 'tool']
    assert [t.get('repeat') for t in tools] == [None, 2, 3]
    assert tools[1]['ok'] is False and 'already called query_logs' in tools[1]['result_preview']
    assert trace.stop_reason == 'loop'
    assert client.requests[-1]['tool_choice'] == 'none'


def test_argument_order_does_not_matter(incident):
    client = FakeClient([reply(tool_calls=[('query_logs', {'contains': 'broker', 'limit': 5})]),
                         reply(tool_calls=[('query_logs', {'limit': 5, 'contains': 'broker'})]),
                         reply(content='done')])
    trace = investigate(client, 'fake-model', incident)
    assert [s.detail.get('repeat') for s in trace.steps if s.kind == 'tool'] == [None, 2]


def test_different_arguments_are_not_repeats(incident):
    client = FakeClient([reply(tool_calls=[('query_logs', {'contains': 'broker'})]),
                         reply(tool_calls=[('query_logs', {'contains': 'redis'})]),
                         reply(content='done')])
    trace = investigate(client, 'fake-model', incident)
    assert [s.detail.get('repeat') for s in trace.steps if s.kind == 'tool'] == [None, None]
    assert trace.stop_reason == 'answered'


def test_pydantic_repeat_is_warned_then_stopped(incident):
    def respond(messages, info):
        if tools_off(info):
            return ModelResponse(parts=[TextPart('## Summary\nStopped.')])
        return ModelResponse(parts=[ToolCallPart('query_logs', {'contains': 'broker'})])
    model = FunctionModel(respond)
    trace = agent.investigate(CONFIG, incident, model=model)
    tools = [s.detail for s in trace.steps if s.kind == 'tool']
    assert [t.get('repeat') for t in tools] == [None, 2, 3]
    assert 'already called query_logs' in tools[1]['result_preview']
    assert trace.stop_reason == 'loop' and trace.report == '## Summary\nStopped.'


def test_retry_after_a_failure_is_not_a_repeat(incident):
    """A call that failed (timeout, tool down) left no result to reuse, so trying it again is fine."""
    (incident.path / 'faults.json').write_text(json.dumps({'get_queue_status': {'fail_always': True}}))
    from incident_agent.tools import Incident
    same = ('get_queue_status', {})
    client = FakeClient([reply(tool_calls=[same]) for _ in range(3)] + [reply(content='done')])
    trace = investigate(client, 'fake-model', Incident(incident.path), tool_settings=ToolSettings(backoff=0))
    assert [s.detail.get('repeat') for s in trace.steps if s.kind == 'tool'] == [None, None, None]
    assert trace.stop_reason == 'answered'


# ---------------------------------------------------------------- review fixes

def test_raw_rerun_of_a_shortened_result_is_not_a_repeat(incident, monkeypatch):
    """Old results are cut with 'run the query again if you need it': doing so must not count as a loop."""
    from incident_agent import loop
    monkeypatch.setattr(loop, 'OLD_RESULT_CHARS', 10)   # every result counts as long enough to be shortened
    a, b, c = (('query_logs', {'contains': q}) for q in ('broker', 'redis', 'worker'))
    client = FakeClient([reply(tool_calls=[a]), reply(tool_calls=[b]), reply(tool_calls=[c]),
                         reply(tool_calls=[a]), reply(content='done')])
    trace = investigate(client, 'fake-model', incident)
    assert [s.detail.get('repeat') for s in trace.steps if s.kind == 'tool'] == [None, None, None, None]
    assert trace.stop_reason == 'answered'


def test_raw_rerun_of_a_short_result_is_still_a_repeat(incident):
    """A small result is never shortened, so asking again later is still a repeat."""
    a, b, c = (('query_logs', {'contains': q}) for q in ('nomatch-a', 'nomatch-b', 'nomatch-c'))
    client = FakeClient([reply(tool_calls=[a]), reply(tool_calls=[b]), reply(tool_calls=[c]),
                         reply(tool_calls=[a]), reply(content='done')])
    trace = investigate(client, 'fake-model', incident)
    assert [s.detail.get('repeat') for s in trace.steps if s.kind == 'tool'] == [None, None, None, 2]


def test_pydantic_rerun_of_a_shortened_result_is_not_a_repeat(incident, monkeypatch):
    monkeypatch.setattr(agent, 'OLD_RESULT_CHARS', 10)
    calls = [[ToolCallPart('query_logs', {'contains': q})] for q in ('broker', 'redis', 'worker', 'broker')]
    model, _ = scripted(*calls, [TextPart('done')])
    trace = agent.investigate(CONFIG, incident, model=model)
    assert [s.detail.get('repeat') for s in trace.steps if s.kind == 'tool'] == [None, None, None, None]
    assert trace.stop_reason == 'answered'
