"""The PydanticAI loop (incident_agent/agent.py), driven by a scripted fake model (no network)."""
import pytest
from pydantic_ai.messages import ModelResponse, RetryPromptPart, TextPart, ToolCallPart, ToolReturnPart
from pydantic_ai.models.function import FunctionModel

from incident_agent import agent
from incident_agent.llm import load_config
from tests.test_loop import incident  # noqa: F401  (pytest fixture)

CONFIG = load_config({})


def scripted(*turns):
    """A fake model that replies with the given parts, one turn per model call, and records each request."""
    requests = []
    replies = list(turns)

    def respond(messages, info):
        requests.append(messages)
        return ModelResponse(parts=list(replies.pop(0)))

    return FunctionModel(respond), requests


def tools_off(info) -> bool:
    return (info.model_settings or {}).get('tool_choice') == 'none'


def test_pydantic_loop_runs_tools_then_returns_report(incident):
    model, _ = scripted(
        [ToolCallPart('query_logs', {'contains': 'broker'}), ToolCallPart('get_service_status', {})],
        [TextPart('## Summary\nWorker lost the broker.')],
    )
    trace = agent.investigate(CONFIG, incident, model=model)

    assert trace.loop == 'pydantic'
    assert trace.stop_reason == 'answered'
    assert trace.report.startswith('## Summary')
    assert [s.kind for s in trace.steps] == ['model', 'tool', 'tool', 'model']
    logs_step = trace.steps[1].detail
    assert logs_step['name'] == 'query_logs' and logs_step['ok'] and logs_step['total_matches'] == 1
    assert trace.request_chars > 0


def test_pydantic_tool_error_goes_back_to_the_model(incident):
    model, requests = scripted(
        [ToolCallPart('query_logs', {'limit': 0})],
        [TextPart('## Summary\nDone.')],
    )
    trace = agent.investigate(CONFIG, incident, model=model)

    # PydanticAI 2.78 turns a tool's ModelRetry into the tool's result (or a retry prompt): either way the
    # model must see the error text in the next request.
    sent_back = [p for p in requests[1][-1].parts if isinstance(p, (RetryPromptPart, ToolReturnPart))]
    assert any('limit must be a positive integer' in str(p.content) for p in sent_back)
    assert trace.steps[1].detail['ok'] is False


def test_pydantic_max_steps_forces_report_even_mid_tool_call(incident):
    def respond(messages, info):
        if tools_off(info):
            return ModelResponse(parts=[TextPart('## Summary\nForced report.')])
        return ModelResponse(parts=[ToolCallPart('query_logs', {'contains': 'broker'})])

    trace = agent.investigate(CONFIG, incident, max_steps=2, model=FunctionModel(respond))

    assert trace.stop_reason == 'max_steps'
    assert trace.report == '## Summary\nForced report.'
    model_steps = [s for s in trace.steps if s.kind == 'model']
    assert len(model_steps) == 3 and model_steps[-1].detail.get('finalise') is True


def test_pydantic_empty_reply_is_not_the_report(incident):
    model, _ = scripted([TextPart('')], [TextPart('## Summary\nThe real report.')])
    trace = agent.investigate(CONFIG, incident, model=model)

    assert trace.report == '## Summary\nThe real report.'
    assert trace.empty_replies == 1
    assert trace.stop_reason == 'answered'


def test_pydantic_repeated_empty_replies_force_a_report(incident):
    def respond(messages, info):
        if tools_off(info):
            return ModelResponse(parts=[TextPart('## Summary\nForced report.')])
        return ModelResponse(parts=[TextPart('')])

    trace = agent.investigate(CONFIG, incident, model=FunctionModel(respond))

    assert trace.report == '## Summary\nForced report.'
    assert trace.stop_reason == 'max_steps'
    assert trace.empty_replies > agent.MAX_EMPTY_REPLIES - 1


def test_pydantic_old_tool_results_are_shortened(incident, monkeypatch):
    monkeypatch.setattr(agent, 'OLD_RESULT_CHARS', 50)
    # different arguments each time: identical calls would now be stopped as a loop (week 2, Thursday)
    calls = [[ToolCallPart('query_logs', {'limit': 10 + i})] for i in range(3)]
    model, requests = scripted(*calls, [TextPart('## Summary\nDone.')])
    agent.investigate(CONFIG, incident, model=model)

    def tool_returns(messages):
        return [p for m in messages for p in m.parts if isinstance(p, ToolReturnPart)]

    first_result_in_round_4 = tool_returns(requests[3])[0]
    newest_result_in_round_4 = tool_returns(requests[3])[-1]
    assert len(first_result_in_round_4.model_response_str()) <= 50 + len(agent.SHORTENED_SUFFIX) + 5
    assert 'Connection to broker lost' in newest_result_in_round_4.model_response_str()


def test_pydantic_whitespace_reply_is_not_the_report(incident):
    model, _ = scripted([TextPart('  \n ')], [TextPart('## Summary\nThe real report.')])
    trace = agent.investigate(CONFIG, incident, model=model)

    assert trace.report == '## Summary\nThe real report.'
    assert trace.empty_replies == 1


def test_pydantic_forced_report_that_still_calls_tools_does_not_crash(incident):
    # A backend that ignores tool_choice='none': the forced report gets one call, not up to 50 more.
    def respond(messages, info):
        return ModelResponse(parts=[ToolCallPart('query_logs', {'contains': 'broker'})])

    trace = agent.investigate(CONFIG, incident, max_steps=2, model=FunctionModel(respond))

    assert trace.stop_reason == 'max_steps'
    assert trace.report == ''
    assert len([s for s in trace.steps if s.kind == 'model']) == 3


def test_pydantic_forced_report_that_is_empty_does_not_crash(incident):
    def respond(messages, info):
        return ModelResponse(parts=[TextPart('')])

    trace = agent.investigate(CONFIG, incident, model=FunctionModel(respond))

    assert trace.stop_reason == 'max_steps'
    assert trace.report == ''


GLITCH = ('I could not investigate: query_logs, get_service_status and get_queue_status all returned '
          '"No such tool available".')   # real wording, SubAPI run 12-04


def test_pydantic_tool_unavailable_reply_is_not_the_report(incident):
    model, requests = scripted(
        [TextPart(GLITCH)],
        [ToolCallPart('query_logs', {'contains': 'broker'})],
        [TextPart('## Summary\nWorker lost the broker.')],
    )
    trace = agent.investigate(CONFIG, incident, model=model)

    assert trace.report.startswith('## Summary')
    assert trace.tool_glitches == 1
    assert any('tool_calls' in str(getattr(p, 'content', '')) for p in requests[1][-1].parts)


def test_pydantic_parallel_tool_steps_keep_the_models_call_order(incident, monkeypatch):
    # Tools run in parallel threads; a slow first tool must still be the first tool step in the trace.
    import time
    from incident_agent import tools
    real = tools.TOOLS['query_logs']
    monkeypatch.setitem(tools.TOOLS, 'query_logs', lambda inc, **kw: (time.sleep(0.3), real(inc, **kw))[1])
    model, _ = scripted(
        [ToolCallPart('query_logs', {'contains': 'broker'}), ToolCallPart('get_service_status', {})],
        [TextPart('## Summary\nDone.')],
    )
    trace = agent.investigate(CONFIG, incident, model=model)

    assert [s.detail['name'] for s in trace.steps if s.kind == 'tool'] == ['query_logs', 'get_service_status']


def test_pydantic_call_with_bad_argument_types_is_a_failed_tool_step(incident):
    model, _ = scripted([ToolCallPart('query_logs', {'limit': 'lots'})], [TextPart('## Summary\nDone.')])
    trace = agent.investigate(CONFIG, incident, model=model)

    tool_steps = [s.detail for s in trace.steps if s.kind == 'tool']
    assert len(tool_steps) == 1
    assert tool_steps[0]['name'] == 'query_logs' and tool_steps[0]['ok'] is False
    assert 'integer' in tool_steps[0]['result_preview']


def test_pydantic_call_to_an_unknown_tool_is_a_failed_tool_step(incident):
    model, _ = scripted([ToolCallPart('restart_service', {})], [TextPart('## Summary\nDone.')])
    trace = agent.investigate(CONFIG, incident, model=model)

    tool_steps = [s.detail for s in trace.steps if s.kind == 'tool']
    assert len(tool_steps) == 1
    assert tool_steps[0]['name'] == 'restart_service' and tool_steps[0]['ok'] is False


# ---------------------------------------------------------------- the harness in the PydanticAI loop (week 2)

import json  # noqa: E402
import time  # noqa: E402

from incident_agent.harness import ToolSettings  # noqa: E402
from incident_agent.tools import Incident  # noqa: E402


def _with_faults(incident, faults):
    (incident.path / 'faults.json').write_text(json.dumps(faults))
    return Incident(incident.path)


def _sent_text(requests) -> str:
    """Everything the model was sent back from tools, as one string."""
    return json.dumps([[getattr(p, 'content', None) for m in messages for p in getattr(m, 'parts', [])]
                       for messages in requests], default=str)


def test_pydantic_timeout_gives_our_message(incident):
    hanging = _with_faults(incident, {'query_logs': {'hang_on_calls': [1]}})
    model, requests = scripted([ToolCallPart('query_logs', {'contains': 'broker'})],
                               [ToolCallPart('query_logs', {'contains': 'broker'})],
                               [TextPart('## Summary\nDone.')])
    started = time.monotonic()
    trace = agent.investigate(CONFIG, hanging, model=model, tool_settings=ToolSettings(timeout=0.2))
    assert time.monotonic() - started < 2.2
    assert 'timed out after 0.2 s. Narrow the query' in _sent_text(requests)
    tool_steps = [s.detail for s in trace.steps if s.kind == 'tool']
    assert tool_steps[0]['timed_out'] is True and tool_steps[0]['ok'] is False
    assert tool_steps[1]['ok'] is True
    assert trace.stop_reason == 'answered'


def test_pydantic_tool_down_does_not_use_the_retry_budget(incident):
    down = _with_faults(incident, {'get_queue_status': {'fail_always': True}})
    calls = [[ToolCallPart('get_queue_status', {})] for _ in range(4)]
    model, requests = scripted(*calls, [TextPart('## Summary\nDone.')])
    trace = agent.investigate(CONFIG, down, model=model, tool_settings=ToolSettings(backoff=0))
    assert trace.stop_reason == 'answered'
    tool_steps = [s.detail for s in trace.steps if s.kind == 'tool']
    assert len(tool_steps) == 4
    assert all(s['ok'] is False and s['attempts'] == 3 for s in tool_steps)
    assert 'is unavailable after 3 attempts' in _sent_text(requests)


def test_pydantic_tool_crash_reaches_the_model(incident, monkeypatch):
    from incident_agent import tools

    def crash(incident):
        raise KeyError('timestamp')
    monkeypatch.setitem(tools.TOOLS, 'get_service_status', crash)
    model, requests = scripted([ToolCallPart('get_service_status', {})], [TextPart('## Summary\nDone.')])
    trace = agent.investigate(CONFIG, incident, model=model)
    assert trace.stop_reason == 'answered'
    assert 'internal error (KeyError' in _sent_text(requests)


def test_faults_never_reach_the_model(incident):
    from incident_agent.loop import investigate as raw_investigate
    from tests.test_loop import FakeClient, reply
    faulty = _with_faults(incident, {'get_service_status': {'fail_on_calls': [1]}})
    model, requests = scripted([ToolCallPart('get_service_status', {})], [TextPart('## Summary\nDone.')])
    agent.investigate(CONFIG, faulty, model=model, tool_settings=ToolSettings(backoff=0))
    client = FakeClient([reply(tool_calls=[('get_service_status', {})]), reply(content='## Summary\nDone.')])
    raw_investigate(client, 'fake-model', _with_faults(incident, {'get_service_status': {'fail_on_calls': [1]}}),
                    tool_settings=ToolSettings(backoff=0))
    for sent in (_sent_text(requests), json.dumps(client.requests, default=str)):
        for word in ('hang_on_calls', 'fail_on_calls', 'faults.json'):
            assert word not in sent


def test_pydantic_three_timeouts_force_the_report(incident):
    hanging = _with_faults(incident, {'query_logs': {'hang_on_calls': [1, 2, 3]}})
    calls = [[ToolCallPart('query_logs', {'contains': 'broker'})] for _ in range(3)]
    model, _ = scripted(*calls, [TextPart('## Summary\nForced.')])
    trace = agent.investigate(CONFIG, hanging, model=model, tool_settings=ToolSettings(timeout=0.1))
    assert trace.stop_reason == 'max_steps'


def test_pydantic_hung_tool_thread_ends_with_the_run(incident):
    """PydanticAI's tool threads are not daemons: a hang left behind would hold up process exit for 60 s."""
    import threading
    hanging = _with_faults(incident, {'query_logs': {'hang_on_calls': [1]}})
    model, _ = scripted([ToolCallPart('query_logs', {})], [TextPart('## Summary\nDone.')])
    agent.investigate(CONFIG, hanging, model=model, tool_settings=ToolSettings(timeout=0.1))
    deadline = time.monotonic() + 1
    while time.monotonic() < deadline:
        left = [t for t in threading.enumerate() if not t.daemon and t is not threading.main_thread()]
        if not left:
            break
        time.sleep(0.05)
    assert left == []


# ---------------------------------------------------------------- conversation out, history in (week 2, Wednesday)

from pydantic_ai.messages import ModelMessagesTypeAdapter, ModelRequest, UserPromptPart  # noqa: E402


def _report_text(message) -> str:
    return ''.join(p.content for p in message.parts if p.part_kind == 'text')


def _first_pydantic_run(incident):
    model, _ = scripted([ToolCallPart('query_logs', {'contains': 'broker'})], [TextPart('## Summary\nDone.')])
    return agent.investigate(CONFIG, incident, model=model)


def test_pydantic_conversation_round_trips(incident):
    trace = _first_pydantic_run(incident)
    messages = ModelMessagesTypeAdapter.validate_json(trace.conversation)
    assert isinstance(messages[-1], ModelResponse) and _report_text(messages[-1]) == '## Summary\nDone.'


def test_pydantic_conversation_after_forced_report(incident):
    def respond(messages, info):
        if tools_off(info):
            return ModelResponse(parts=[TextPart('## Summary\nForced.')])
        return ModelResponse(parts=[ToolCallPart('get_service_status', {})])
    trace = agent.investigate(CONFIG, incident, max_steps=1, model=FunctionModel(respond))
    assert trace.stop_reason == 'max_steps'
    last = [m for m in ModelMessagesTypeAdapter.validate_json(trace.conversation) if isinstance(m, ModelResponse)][-1]
    assert _report_text(last) == '## Summary\nForced.'


def test_pydantic_follow_up_sees_earlier_findings(incident):
    first = _first_pydantic_run(incident)
    model, requests = scripted([TextPart('Because the revision did not change.')])
    trace = agent.investigate(CONFIG, incident, report='why not a deploy?', model=model, history=first.conversation)
    sent = _sent_text(requests[:1])
    assert 'Connection to broker lost' in sent and '## Summary' in sent and 'why not a deploy?' in sent
    assert trace.kind == 'follow-up' and trace.question == 'why not a deploy?'
    assert trace.stop_reason == 'answered' and trace.report == 'Because the revision did not change.'


def test_pydantic_gemini_signature_survives(incident):
    history = ModelMessagesTypeAdapter.dump_json([
        ModelRequest(parts=[UserPromptPart('report')]),
        ModelResponse(parts=[ToolCallPart('get_service_status', {}, tool_call_id='c1',
                                          provider_details={'thought_signature': 'sig-123'})]),
        ModelRequest(parts=[ToolReturnPart('get_service_status', {'ok': True}, tool_call_id='c1')]),
        ModelResponse(parts=[TextPart('## Summary\nx')]),
    ]).decode()
    model, _ = scripted([TextPart('answer')])
    trace = agent.investigate(CONFIG, incident, report='q?', model=model, history=history)
    assert 'sig-123' in trace.conversation


def test_pydantic_follow_up_drops_an_unanswered_request(incident):
    history = ModelMessagesTypeAdapter.dump_json([
        ModelRequest(parts=[UserPromptPart('report')]), ModelResponse(parts=[TextPart('## Summary\nx')]),
        ModelRequest(parts=[UserPromptPart('dangling')]),
    ]).decode()
    model, requests = scripted([TextPart('answer')])
    agent.investigate(CONFIG, incident, report='q?', model=model, history=history)
    assert 'dangling' not in _sent_text(requests)


def test_pydantic_failed_forced_report_keeps_the_evidence(incident):
    """Review fix: a failed forced report used to leave a conversation that _resume emptied completely."""
    history = ModelMessagesTypeAdapter.dump_json([
        ModelRequest(parts=[UserPromptPart('Reports are missing.')]),
        ModelResponse(parts=[ToolCallPart('query_logs', {'contains': 'broker'}, tool_call_id='c1')]),
        ModelRequest(parts=[ToolReturnPart('query_logs', {'entries': ['Connection to broker lost']},
                                           tool_call_id='c1')]),
        ModelResponse(parts=[ToolCallPart('get_service_status', {}, tool_call_id='c2')]),
        ModelRequest(parts=[ToolReturnPart('get_service_status', {'serving_revision': 'rev-1'}, tool_call_id='c2')]),
        ModelRequest(parts=[UserPromptPart('You have reached the step limit.')]),
    ]).decode()
    model, requests = scripted([TextPart('answer')])
    agent.investigate(CONFIG, incident, report='q?', model=model, history=history)
    sent = _sent_text(requests)
    assert 'Connection to broker lost' in sent and 'rev-1' in sent


def test_pydantic_failed_forced_report_saves_a_placeholder(incident):
    from incident_agent.loop import NO_REPORT

    def respond(messages, info):   # the backend ignores tool_choice='none' and keeps calling tools
        return ModelResponse(parts=[ToolCallPart('get_service_status', {})])
    trace = agent.investigate(CONFIG, incident, max_steps=1, model=FunctionModel(respond))
    assert trace.report == ''
    messages = ModelMessagesTypeAdapter.validate_json(trace.conversation)
    assert isinstance(messages[-1], ModelResponse) and _report_text(messages[-1]) == NO_REPORT
    assert 'serving_revision' in trace.conversation   # the evidence is still there
