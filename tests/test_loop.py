"""The raw loop and tools, with a scripted fake model (no network)."""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from incident_agent.loop import investigate
from incident_agent.tools import Incident, ToolError, query_logs, run_tool


@pytest.fixture
def incident(tmp_path: Path) -> Incident:
    (tmp_path / 'report.txt').write_text('Reports are missing.')
    (tmp_path / 'system.md').write_text('A Django app with a Celery worker.')
    (tmp_path / 'service.json').write_text(json.dumps({'serving_revision': 'rev-1'}))
    (tmp_path / 'deploys.json').write_text(json.dumps({'builds': []}))
    logs = [
        {'timestamp': '2026-11-20T05:37:20Z', 'severity': 'DEFAULT', 'kind': 'app',
         'message': 'Task jobs.tasks.process_pending_emails succeeded in 0.01s'},
        {'timestamp': '2026-11-20T05:38:33Z', 'severity': 'WARNING', 'kind': 'app',
         'message': 'consumer: Connection to broker lost. Trying to re-establish the connection...'},
        {'timestamp': '2026-11-25T10:59:26Z', 'severity': 'WARNING', 'kind': 'request', 'method': 'POST',
         'url': 'https://app.example.com/interviews/api/save-assessment/', 'status': 400, 'latency_ms': 3000},
    ]
    (tmp_path / 'logs.jsonl').write_text('\n'.join(json.dumps(e) for e in logs) + '\n')
    return Incident(tmp_path)


def test_query_logs_filters_and_reports_coverage(incident):
    result = query_logs(incident, contains='broker|redis')
    assert result['total_matches'] == 1
    assert 'Connection to broker lost' in result['entries'][0]
    assert [w['from'][:10] for w in result['log_coverage']] == ['2026-11-20', '2026-11-25']


def test_query_logs_time_window_kind_and_order(incident):
    assert query_logs(incident, kind='request')['entries'][0].endswith('-> 400 (3000 ms)')
    assert query_logs(incident, start='2026-11-21T00:00:00Z')['total_matches'] == 1
    newest = query_logs(incident, newest_first=True, limit=1)
    assert newest['returned'] == 1 and '10:59:26' in newest['entries'][0]


def test_capped_results_say_what_was_hidden(incident):
    capped = query_logs(incident, limit=1)
    assert capped['returned'] == 1 and capped['total_matches'] == 3
    assert 'Showing the oldest 1 of 3' in capped['note']
    assert '2 more matches are NOT shown' in capped['note']
    assert 'newest_first=true' in capped['note']
    assert '2026-11-25T10:59:26Z' in capped['note']  # the hidden period is named
    newest = query_logs(incident, limit=1, newest_first=True)
    assert 'newest_first=false' in newest['note']
    assert 'note' not in query_logs(incident, limit=10)


def test_bad_arguments_become_tool_errors(incident):
    with pytest.raises(ToolError):
        query_logs(incident, kind='metrics')
    with pytest.raises(ToolError):
        run_tool(incident, 'query_logs', {'grep': 'x'})
    with pytest.raises(ToolError):
        run_tool(incident, 'restart_service', {})


class FakeClient:
    """Returns scripted responses and records every request."""

    def __init__(self, responses):
        self.responses = list(responses)
        self.requests = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        self.requests.append(kwargs)
        return self.responses.pop(0)


def reply(content=None, tool_calls=None, tokens=(100, 20)):
    calls = [SimpleNamespace(id=f'call_{i}', function=SimpleNamespace(name=name, arguments=json.dumps(args)))
             for i, (name, args) in enumerate(tool_calls or [])]
    message = SimpleNamespace(content=content, tool_calls=calls or None)
    usage = SimpleNamespace(prompt_tokens=tokens[0], completion_tokens=tokens[1])
    return SimpleNamespace(choices=[SimpleNamespace(message=message)], usage=usage)


def test_loop_runs_tools_then_returns_report(incident):
    client = FakeClient([
        reply(tool_calls=[('query_logs', {'contains': 'broker'}), ('get_service_status', {})]),
        reply(content='## Summary\nWorker lost the broker.'),
    ])
    trace = investigate(client, 'fake-model', incident)

    assert trace.stop_reason == 'answered'
    assert trace.report.startswith('## Summary')
    assert [s.kind for s in trace.steps] == ['model', 'tool', 'tool', 'model']
    assert trace.input_tokens == 200 and trace.output_tokens == 40
    second = client.requests[1]['messages']
    tool_messages = [m for m in second if m['role'] == 'tool']
    assert [m['tool_call_id'] for m in tool_messages] == ['call_0', 'call_1']
    assert 'Connection to broker lost' in tool_messages[0]['content']


def test_tool_error_goes_back_to_the_model(incident):
    client = FakeClient([
        reply(tool_calls=[('query_logs', {'kind': 'metrics'})]),
        reply(content='done'),
    ])
    trace = investigate(client, 'fake-model', incident)
    tool_step = trace.steps[1]
    assert tool_step.detail['ok'] is False
    tool_message = [m for m in client.requests[1]['messages'] if m['role'] == 'tool'][0]
    assert 'kind must be' in tool_message['content']


def test_max_steps_forces_a_final_report_without_tools(incident):
    # different calls each time: three identical ones would now be stopped as a loop (week 2, Thursday)
    looping = [reply(tool_calls=[('query_logs', {'contains': f'q{i}'})]) for i in range(3)]
    client = FakeClient(looping + [reply(content='Report with what I have.')])
    trace = investigate(client, 'fake-model', incident, max_steps=3)

    assert trace.stop_reason == 'max_steps'
    assert trace.report == 'Report with what I have.'
    assert len(client.requests) == 4
    assert client.requests[-1]['tool_choice'] == 'none'
    assert 'step limit' in client.requests[-1]['messages'][-1]['content']


def test_empty_reply_is_not_taken_as_the_report(incident):
    client = FakeClient([
        reply(tool_calls=[('get_service_status', {})]),
        reply(content=''),                                   # empty: no text, no tool calls
        reply(content='## Summary\nWorker lost the broker.'),
    ])
    trace = investigate(client, 'fake-model', incident)
    assert trace.stop_reason == 'answered'
    assert trace.report.startswith('## Summary')
    assert trace.empty_replies == 1
    assert 'last reply was empty' in client.requests[2]['messages'][-1]['content']


def test_repeated_empty_replies_force_a_final_report(incident):
    client = FakeClient([reply(content='') for _ in range(3)] + [reply(content='Report anyway.')])
    trace = investigate(client, 'fake-model', incident, max_steps=10)
    assert trace.empty_replies == 3
    assert trace.stop_reason == 'max_steps'
    assert trace.report == 'Report anyway.'
    assert client.requests[-1]['tool_choice'] == 'none'


def test_old_tool_results_are_shortened_to_save_tokens(incident, monkeypatch):
    from incident_agent import loop
    monkeypatch.setattr(loop, 'OLD_RESULT_CHARS', 50)
    rounds = [reply(tool_calls=[('query_logs', {})]) for _ in range(3)]
    client = FakeClient(rounds + [reply(content='done')])
    trace = investigate(client, 'fake-model', incident)
    last = client.requests[-1]['messages']
    tool_messages = [m['content'] for m in last if m['role'] == 'tool']
    assert 'older result shortened' in tool_messages[0]       # round 1: shortened
    assert 'older result shortened' not in tool_messages[-1]  # newest round: whole
    assert trace.request_chars > 0


def test_backend_extra_fields_on_tool_calls_are_sent_back(incident):
    """Gemini's thought_signature must come back unchanged, or the next call fails (400)."""
    from openai.types.chat import ChatCompletionMessageToolCall

    call = ChatCompletionMessageToolCall.model_validate({
        'id': 'call_g1', 'type': 'function',
        'function': {'name': 'get_service_status', 'arguments': '{}'},
        'extra_content': {'google': {'thought_signature': 'sig-123'}},
    })
    first = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=None, tool_calls=[call]))],
                            usage=None)
    client = FakeClient([first, reply(content='done')])
    investigate(client, 'fake-model', incident)
    echoed = [m for m in client.requests[1]['messages'] if m['role'] == 'assistant'][0]['tool_calls'][0]
    assert echoed['extra_content'] == {'google': {'thought_signature': 'sig-123'}}
    assert echoed['function']['name'] == 'get_service_status'


QUEUE = {'as_of': '2026-11-25T11:45:00Z', 'broker': {'url': 'redis://10.0.0.3:6379/0', 'reachable': True},
         'workers': [{'name': 'celery@localhost', 'responding': False, 'last_heartbeat': '2026-11-20T05:38:32Z'}],
         'queues': [{'name': 'celery', 'waiting': 3, 'waiting_by_task': {'interviews.tasks.process_transcript_and_assess': 3}}],
         'tasks': {}}


def test_queue_status_returns_snapshot(incident):
    (incident.path / 'queue.json').write_text(json.dumps(QUEUE))
    result = run_tool(Incident(incident.path), 'get_queue_status', {})
    assert result['workers'][0]['responding'] is False
    assert result['queues'][0]['waiting'] == 3


def test_queue_status_without_snapshot_is_a_tool_error(incident):
    with pytest.raises(ToolError, match='no queue snapshot'):
        run_tool(incident, 'get_queue_status', {})


GLITCH = ('I tried to start the investigation, but the tools returned "No such tool available" for query_logs, '
          'get_service_status and get_queue_status. I have no evidence.')   # real wording, SubAPI run 12-04


def test_tool_unavailable_reply_is_not_taken_as_the_report(incident):
    client = FakeClient([
        reply(content=GLITCH),
        reply(tool_calls=[('query_logs', {'contains': 'broker'})]),
        reply(content='## Summary\nWorker lost the broker.'),
    ])
    trace = investigate(client, 'fake-model', incident)

    assert trace.report.startswith('## Summary')
    assert trace.tool_glitches == 1
    # (FakeClient keeps a reference to the live message list, so search it rather than index it)
    user_prompts = [m['content'] for m in client.requests[1]['messages'] if m['role'] == 'user']
    assert any('tool_calls' in text for text in user_prompts)


def test_a_normal_report_is_not_mistaken_for_a_tool_glitch(incident):
    client = FakeClient([reply(content='## Summary\nThe AI provider was unavailable for 40 minutes.')])
    trace = investigate(client, 'fake-model', incident)
    assert trace.tool_glitches == 0 and trace.stop_reason == 'answered'


def test_prompt_asks_to_name_who_is_affected_and_how_it_started():
    from incident_agent.loop import SYSTEM_PROMPT
    text = ' '.join(SYSTEM_PROMPT.split()).lower()
    assert 'name them' in text
    assert 'how their data got into that state' in text


# ---------------------------------------------------------------- the harness in the raw loop (week 2)

def _tool_messages(client, request_index):
    return [m['content'] for m in client.requests[request_index]['messages'] if m['role'] == 'tool']


def test_raw_loop_hang_does_not_block_the_run(incident):
    import time
    from incident_agent.harness import ToolSettings
    (incident.path / 'faults.json').write_text(json.dumps({'query_logs': {'hang_on_calls': [1]}}))
    hanging = Incident(incident.path)
    client = FakeClient([
        reply(tool_calls=[('query_logs', {'contains': 'broker'})]),
        reply(tool_calls=[('query_logs', {'contains': 'broker'})]),
        reply(content='## Summary\nDone.'),
    ])
    started = time.monotonic()
    trace = investigate(client, 'fake-model', hanging, tool_settings=ToolSettings(timeout=0.2))
    assert time.monotonic() - started < 2.2
    tool_steps = [s.detail for s in trace.steps if s.kind == 'tool']
    assert tool_steps[0]['timed_out'] is True and tool_steps[0]['ok'] is False
    assert 'timed out after 0.2 s' in _tool_messages(client, 1)[0]
    assert tool_steps[1]['ok'] is True and tool_steps[1]['attempts'] == 1


def test_raw_loop_tool_crash_reaches_the_model(incident, monkeypatch):
    from incident_agent import tools

    def crash(incident):
        raise KeyError('timestamp')
    monkeypatch.setitem(tools.TOOLS, 'get_service_status', crash)
    client = FakeClient([reply(tool_calls=[('get_service_status', {})]), reply(content='## Summary\nDone.')])
    trace = investigate(client, 'fake-model', incident)
    assert trace.stop_reason == 'answered'
    assert 'internal error (KeyError' in _tool_messages(client, 1)[0]


def test_raw_loop_records_retries(incident):
    from incident_agent.harness import ToolSettings
    (incident.path / 'faults.json').write_text(json.dumps({'get_service_status': {'fail_on_calls': [1, 2]}}))
    client = FakeClient([reply(tool_calls=[('get_service_status', {})]), reply(content='## Summary\nDone.')])
    trace = investigate(client, 'fake-model', Incident(incident.path), tool_settings=ToolSettings(backoff=0))
    step = next(s.detail for s in trace.steps if s.kind == 'tool')
    assert step['attempts'] == 3 and step['ok'] is True
    assert step['retry_errors'] == ['Connection reset by peer'] * 2


def test_raw_loop_three_timeouts_do_not_force_the_report(incident):
    """The known difference (spec §2): PydanticAI counts timeouts against its retry budget, the raw loop doesn't."""
    from incident_agent.harness import ToolSettings
    (incident.path / 'faults.json').write_text(json.dumps({'query_logs': {'hang_on_calls': [1, 2, 3]}}))
    client = FakeClient([reply(tool_calls=[('query_logs', {'contains': 'broker'})]) for _ in range(3)]
                        + [reply(content='## Summary\nDone.')])
    trace = investigate(client, 'fake-model', Incident(incident.path), tool_settings=ToolSettings(timeout=0.1))
    assert trace.stop_reason == 'answered'


# ---------------------------------------------------------------- conversation out, history in (week 2, Wednesday)

def _first_run(incident):
    client = FakeClient([reply(tool_calls=[('query_logs', {'contains': 'broker'})]),
                         reply(content='## Summary\nDone.')])
    return investigate(client, 'fake-model', incident)


def test_raw_conversation_ends_with_the_report(incident):
    trace = _first_run(incident)
    assert json.loads(trace.conversation)[-1] == {'role': 'assistant', 'content': '## Summary\nDone.'}
    assert 'conversation' not in json.loads(trace.to_json())


def test_raw_forced_report_is_in_the_conversation(incident):
    client = FakeClient([reply(tool_calls=[('get_service_status', {})]), reply(content='## Summary\nForced.')])
    trace = investigate(client, 'fake-model', incident, max_steps=1)
    assert trace.stop_reason == 'max_steps'
    assert json.loads(trace.conversation)[-1] == {'role': 'assistant', 'content': '## Summary\nForced.'}


def test_raw_follow_up_sees_earlier_findings(incident):
    first = _first_run(incident)
    client = FakeClient([reply(content='Because the revision did not change.')])
    trace = investigate(client, 'fake-model', incident, report='why not a deploy?', history=first.conversation,
                        max_steps=8)
    sent = json.dumps(client.requests[0]['messages'])
    assert 'Connection to broker lost' in sent and '## Summary\\nDone.' in sent
    assert 'why not a deploy?' in client.requests[0]['messages'][-1]['content']
    assert client.requests[0]['messages'][-1]['role'] == 'user'
    assert trace.kind == 'follow-up' and trace.question == 'why not a deploy?'
    assert trace.stop_reason == 'answered' and trace.report == 'Because the revision did not change.'


def test_raw_follow_up_uses_todays_system_prompt(incident):
    from incident_agent.loop import SYSTEM_PROMPT
    history = json.dumps([{'role': 'system', 'content': 'OLD PROMPT'}, {'role': 'user', 'content': 'report'},
                          {'role': 'assistant', 'content': '## Summary\nx'}])
    client = FakeClient([reply(content='answer')])
    investigate(client, 'fake-model', incident, report='q?', history=history)
    assert client.requests[0]['messages'][0] == {'role': 'system',
                                                 'content': SYSTEM_PROMPT.format(system_map=incident.system_map)}


def test_raw_follow_up_drops_an_unanswered_request(incident):
    history = json.dumps([{'role': 'system', 'content': 'x'}, {'role': 'user', 'content': 'report'},
                          {'role': 'assistant', 'content': 'r'}, {'role': 'user', 'content': 'dangling'}])
    client = FakeClient([reply(content='answer')])
    investigate(client, 'fake-model', incident, report='q?', history=history)
    assert 'dangling' not in json.dumps(client.requests[0]['messages'])


def test_raw_follow_up_can_call_tools_and_is_capped(incident):
    from incident_agent.loop import FOLLOW_UP_FINALISE_PROMPT
    first = _first_run(incident)
    client = FakeClient([reply(tool_calls=[('get_service_status', {})]), reply(content='capped answer')])
    trace = investigate(client, 'fake-model', incident, report='q?', history=first.conversation, max_steps=1)
    assert [s.kind for s in trace.steps] == ['model', 'tool', 'model']
    assert client.requests[1]['messages'][-1]['content'] == FOLLOW_UP_FINALISE_PROMPT
    assert trace.report == 'capped answer'


def test_raw_empty_forced_report_is_saved_as_a_placeholder(incident):
    """Review fix: an empty assistant message may be rejected by the backend on the next follow-up."""
    from incident_agent.loop import NO_REPORT
    client = FakeClient([reply(tool_calls=[('get_service_status', {})]), reply(content='')])
    trace = investigate(client, 'fake-model', incident, max_steps=1)
    assert trace.report == ''
    assert json.loads(trace.conversation)[-1] == {'role': 'assistant', 'content': NO_REPORT}
