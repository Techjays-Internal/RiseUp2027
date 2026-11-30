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
    call = [ToolCallPart('query_logs', {})]
    model, requests = scripted(call, call, call, [TextPart('## Summary\nDone.')])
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
