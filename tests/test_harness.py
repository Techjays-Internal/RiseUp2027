"""The tool harness: timeout, retries with backoff, catch-all, injected faults (no network)."""
import json
import time

import pytest

from incident_agent import tools
from incident_agent.harness import ToolSettings, call_tool, load_tool_settings, timeout_message
from incident_agent.tools import Incident, ToolError, TransientToolError
from tests.test_loader import make

FAST = ToolSettings(timeout=None, max_retries=2, backoff=0.5)


@pytest.fixture
def incident(tmp_path):
    return Incident(make(tmp_path))


def faulty(tmp_path, faults, name='faulty'):
    folder = tmp_path / name
    folder.mkdir()
    return Incident(make(folder, faults_json=json.dumps(faults)))


def run(incident, name, settings=FAST, arguments=None):
    sleeps = []
    outcome = call_tool(incident, name, arguments or {}, settings, sleep=sleeps.append)
    return outcome, sleeps


def flaky(failures, error='503'):
    """A tool that raises TransientToolError ``failures`` times, then works."""
    calls = []

    def tool(incident):
        calls.append(1)
        if len(calls) <= failures:
            raise TransientToolError(error)
        return {'status': 'ok'}
    return tool


def test_ok_call_returns_result(incident):
    outcome, _ = run(incident, 'get_service_status')
    assert outcome.kind == 'ok' and outcome.attempts == 1
    assert outcome.result['service'] == {'serving_revision': 'rev-1'}
    assert outcome.trace_fields() == {'attempts': 1, 'timed_out': False, 'retry_errors': []}


def test_transient_error_is_retried_with_backoff(incident, monkeypatch):
    monkeypatch.setitem(tools.TOOLS, 'get_service_status', flaky(2))
    outcome, sleeps = run(incident, 'get_service_status')
    assert outcome.kind == 'ok' and outcome.attempts == 3
    assert outcome.retry_errors == ['503', '503']
    assert sleeps == [0.5, 1.0]


def test_retries_used_up_gives_final_message(incident, monkeypatch):
    monkeypatch.setitem(tools.TOOLS, 'get_queue_status', flaky(99))
    outcome, _ = run(incident, 'get_queue_status')
    assert outcome.kind == 'failed' and outcome.attempts == 3
    assert outcome.error.startswith('get_queue_status is unavailable after 3 attempts (last error: 503)')
    assert 'say in the report what could not be checked' in outcome.error


def test_bad_call_is_not_retried(incident):
    outcome, sleeps = run(incident, 'query_logs', arguments={'limit': 0})
    assert outcome.kind == 'bad_call' and outcome.attempts == 1
    assert outcome.error == 'limit must be a positive integer'
    assert sleeps == []


def test_unknown_tool_is_a_bad_call(incident):
    outcome, _ = run(incident, 'restart_service')
    assert outcome.kind == 'bad_call'


def test_unavailable_tool_is_failed_without_retry(incident):
    outcome, sleeps = run(incident, 'get_queue_status')   # no queue.json
    assert outcome.kind == 'failed' and outcome.attempts == 1 and sleeps == []
    assert 'no queue snapshot' in outcome.error


def test_internal_error_is_one_short_line(incident, monkeypatch):
    def crash(incident):
        raise KeyError('Traceback (most recent call last):\n' + 'x' * 500)
    monkeypatch.setitem(tools.TOOLS, 'get_service_status', crash)
    outcome, _ = run(incident, 'get_service_status')
    assert outcome.kind == 'failed'
    assert '\n' not in outcome.error and 'KeyError' in outcome.error
    assert 'Traceback' not in outcome.error
    inside = outcome.error[outcome.error.index('internal error (') + len('internal error ('):
                           outcome.error.rindex('). Try')]
    assert len(inside) <= 200   # '<Type>: <message>' together, as the spec says
    assert outcome.error.endswith('Try a different query or another tool.')


def test_timeout_is_not_retried(incident, monkeypatch):
    def slow(incident, **kwargs):
        time.sleep(1)
        return {}
    monkeypatch.setitem(tools.TOOLS, 'query_logs', slow)
    started = time.monotonic()
    outcome, sleeps = run(incident, 'query_logs', settings=ToolSettings(timeout=0.05))
    assert time.monotonic() - started < 0.5
    assert outcome.kind == 'failed' and outcome.timed_out and outcome.attempts == 1 and sleeps == []
    assert outcome.error == timeout_message('query_logs', 0.05)


def test_timeout_message_says_what_to_do():
    assert timeout_message('query_logs', 10) == (
        "query_logs timed out after 10 s. Narrow the query (shorter start/end window, a 'contains' filter, "
        'or a smaller limit) and try again.')


def test_no_timeout_when_disabled(incident, monkeypatch):
    def slowish(incident, **kwargs):
        time.sleep(0.1)
        return {'ok': True}
    monkeypatch.setitem(tools.TOOLS, 'query_logs', slowish)
    outcome, _ = run(incident, 'query_logs', settings=ToolSettings(timeout=None))
    assert outcome.kind == 'ok'


def test_faults_fail_on_calls(tmp_path):
    incident = faulty(tmp_path, {'get_service_status': {'fail_on_calls': [1, 2], 'error': '503 Service Unavailable'}})
    outcome, _ = run(incident, 'get_service_status')
    assert outcome.kind == 'ok' and outcome.attempts == 3
    assert outcome.retry_errors == ['503 Service Unavailable'] * 2


def test_faults_fail_always(tmp_path):
    incident = faulty(tmp_path, {'get_queue_status': {'fail_always': True}})
    outcome, _ = run(incident, 'get_queue_status')
    assert outcome.kind == 'failed' and 'Connection reset by peer' in outcome.error


def test_faults_hang_times_out(tmp_path):
    incident = faulty(tmp_path, {'query_logs': {'hang_on_calls': [1]}})
    first, _ = run(incident, 'query_logs', settings=ToolSettings(timeout=0.05))
    assert first.timed_out
    second, _ = run(incident, 'query_logs', settings=ToolSettings(timeout=0.05))
    assert second.kind == 'ok'


def test_fault_counters_are_per_incident(tmp_path):
    folder = faulty(tmp_path, {'get_service_status': {'fail_on_calls': [1]}}).path
    for _ in range(2):
        outcome, _ = run(Incident(folder), 'get_service_status', settings=ToolSettings(timeout=None, max_retries=0))
        assert outcome.kind == 'failed'


def test_load_tool_settings():
    assert load_tool_settings({}) == ToolSettings(timeout=10.0, max_retries=2, backoff=0.5)
    custom = load_tool_settings({'TOOL_TIMEOUT_SECONDS': '3', 'TOOL_MAX_RETRIES': '0', 'TOOL_BACKOFF_SECONDS': '0.1'})
    assert custom == ToolSettings(timeout=3.0, max_retries=0, backoff=0.1)


def test_error_inside_a_tool_is_not_blamed_on_the_model(incident, monkeypatch):
    """Review fix: a TypeError raised inside the tool is the tool's failure, not 'bad arguments'."""
    def broken(incident):
        return None['x']   # TypeError: 'NoneType' object is not subscriptable
    monkeypatch.setitem(tools.TOOLS, 'get_service_status', broken)
    outcome, _ = run(incident, 'get_service_status')
    assert outcome.kind == 'failed'
    assert 'internal error (TypeError' in outcome.error


def test_unexpected_argument_is_still_a_bad_call(incident):
    outcome, _ = run(incident, 'query_logs', arguments={'grep': 'x'})
    assert outcome.kind == 'bad_call' and 'Bad arguments for query_logs' in outcome.error


def test_traceback_in_the_middle_never_reaches_the_model(incident, monkeypatch):
    def crash(incident):
        raise RuntimeError('worker died:\nTraceback (most recent call last):\n  File "/srv/app/x.py", line 3\n'
                           'ValueError: boom')
    monkeypatch.setitem(tools.TOOLS, 'get_service_status', crash)
    outcome, _ = run(incident, 'get_service_status')
    assert 'Traceback' not in outcome.error and 'File "' not in outcome.error
    assert 'worker died' in outcome.error and 'ValueError: boom' in outcome.error
