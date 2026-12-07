"""Sessions: save an investigation, load it, continue it with follow-up questions (no network)."""
import json
import os
import shutil
from pathlib import Path

import pytest

from incident_agent import session as sessions
from incident_agent.llm import load_config
from incident_agent.loop import Trace
from incident_agent.runner import run_investigation
from incident_agent.session import SessionError, continue_session, load_session, save_investigation, session_cost
from tests.test_loop import FakeClient, incident, reply  # noqa: F401  (incident is a fixture)

CONFIG = load_config({})   # subapi / claude
# Conversations valid in both loops' formats: an empty one, and one PydanticAI model reply.
FIRST = '[]'
SECOND = ('[{"parts":[{"content":"second","part_kind":"text"}],"kind":"response",'
          '"timestamp":"2026-12-11T10:30:00Z"}]')


def fake_trace(conversation=FIRST, cost=0.01, kind='investigation', question='report'):
    trace = Trace(incident='x', backend=CONFIG.backend, model=CONFIG.model, max_steps=8, started=0,
                  stop_reason='answered', report='answer', kind=kind, question=question, cost_usd=cost)
    trace.conversation = conversation
    return trace


class FakeRun:
    """Stands in for runner.run_investigation and records what it was given."""

    def __init__(self, conversation=SECOND):
        self.calls, self.conversation = [], conversation

    def __call__(self, config, loop, incident, report=None, max_steps=15, history=None):
        self.calls.append({'loop': loop, 'report': report, 'max_steps': max_steps, 'history': history})
        return fake_trace(self.conversation, kind='follow-up', question=report)


@pytest.fixture
def dirs(tmp_path):
    return {'sessions_dir': tmp_path / 'sessions', 'traces_dir': tmp_path / 'traces'}


def saved(incident, dirs, loop='pydantic', config=CONFIG):
    trace = fake_trace()
    trace_path = dirs['traces_dir'] / 'tiny-20261211-103000.json'
    folder = save_investigation(trace, str(incident.path), config, loop, trace_path, sessions_dir=dirs['sessions_dir'])
    return trace, folder


def test_save_then_load(incident, dirs):
    trace, folder = saved(incident, dirs)
    assert folder.name == 'tiny-20261211-103000' and trace.session_id == folder.name
    found, meta, messages = load_session(folder.name, sessions_dir=dirs['sessions_dir'])
    assert found == folder and messages == FIRST
    assert [t['kind'] for t in meta['turns']] == ['investigation']
    assert (meta['backend'], meta['model'], meta['loop'], meta['incident']) == \
        (CONFIG.backend, CONFIG.model, 'pydantic', str(incident.path))


def test_session_ref_can_be_id_or_path(incident, dirs):
    _, folder = saved(incident, dirs)
    for ref in (folder.name, str(folder), str(folder) + '/'):
        assert load_session(ref, sessions_dir=dirs['sessions_dir'])[0].resolve() == folder.resolve()


def test_continue_passes_history_and_question(incident, dirs):
    _, folder = saved(incident, dirs)
    run = FakeRun()
    trace, trace_path = continue_session(folder.name, 'why?', CONFIG, 'pydantic', run=run, **dirs)
    assert run.calls == [{'loop': 'pydantic', 'report': 'why?', 'max_steps': 8, 'history': FIRST}]
    _, meta, messages = load_session(folder.name, sessions_dir=dirs['sessions_dir'])
    assert messages == SECOND
    assert [t['kind'] for t in meta['turns']] == ['investigation', 'follow-up']
    assert meta['turns'][1]['question'] == 'why?' and meta['turns'][1]['trace'] == str(trace_path)
    assert json.loads(trace_path.read_text())['session_id'] == folder.name


def test_follow_ups_are_numbered(incident, dirs):
    _, folder = saved(incident, dirs)
    first = continue_session(folder.name, 'one?', CONFIG, 'pydantic', run=FakeRun(), **dirs)[1]
    second = continue_session(folder.name, 'two?', CONFIG, 'pydantic', run=FakeRun(), **dirs)[1]
    assert (first.name, second.name) == (f'{folder.name}-followup-1.json', f'{folder.name}-followup-2.json')
    assert first.exists() and second.exists()


@pytest.mark.parametrize('env, loop', [
    ({'LLM_BACKEND': 'gemini', 'GEMINI_API_KEY': 'k'}, 'pydantic'),
    ({'SUBAPI_MODEL': 'claude/opus'}, 'pydantic'),
    ({}, 'raw'),
])
def test_mismatch_is_refused(incident, dirs, env, loop):
    _, folder = saved(incident, dirs)
    run = FakeRun()
    with pytest.raises(SessionError) as error:
        continue_session(folder.name, 'why?', load_config(env), loop, run=run, **dirs)
    assert 'subapi/claude, loop=pydantic' in str(error.value)
    assert run.calls == []


def test_missing_session_and_incident(incident, dirs):
    with pytest.raises(SessionError, match='No session'):
        load_session('nope', sessions_dir=dirs['sessions_dir'])
    copy = incident.path.parent / 'copy'
    shutil.copytree(incident.path, copy)
    trace_path = dirs['traces_dir'] / 'copy-20261211-103000.json'
    save_investigation(fake_trace(), str(copy), CONFIG, 'pydantic', trace_path, sessions_dir=dirs['sessions_dir'])
    shutil.rmtree(copy)
    with pytest.raises(SessionError, match='incident'):
        continue_session('copy-20261211-103000', 'why?', CONFIG, 'pydantic', run=FakeRun(), **dirs)


@pytest.mark.parametrize('loop', ['raw', 'pydantic'])
def test_unreadable_messages_is_a_session_error(incident, dirs, loop, monkeypatch):
    from incident_agent import runner
    monkeypatch.setattr(runner, 'make_client', lambda config: FakeClient([]))
    _, folder = saved(incident, dirs, loop=loop)
    (folder / 'messages.json').write_text('[{"trunc')
    with pytest.raises(SessionError, match='could not be read'):
        continue_session(folder.name, 'why?', CONFIG, loop, run=run_investigation, **dirs)


def test_atomic_write_keeps_old_file(incident, dirs, monkeypatch):
    _, folder = saved(incident, dirs)
    before = (folder / 'session.json').read_text()

    def broken_replace(src, dst):
        raise OSError('disk full')
    monkeypatch.setattr(sessions.os, 'replace', broken_replace)
    with pytest.raises(OSError):
        continue_session(folder.name, 'why?', CONFIG, 'pydantic', run=FakeRun(), **dirs)
    monkeypatch.undo()
    assert (folder / 'session.json').read_text() == before
    assert sorted(p.name for p in folder.iterdir()) == ['messages.json', 'session.json']


def test_session_cost_skips_unknown():
    turns = [{'cost_usd': 0.2}, {'cost_usd': None}, {'cost_usd': 0.05}]
    assert session_cost({'turns': turns}) == pytest.approx(0.25)
    assert session_cost({'turns': [{'cost_usd': None}]}) is None


@pytest.mark.parametrize('meta', ['{"id": "x"}', '[]', '{"turns": "nope"}'])
def test_session_json_without_turns_is_a_session_error(incident, dirs, meta):
    """Review fix: used to crash with a traceback, after the paid model call."""
    _, folder = saved(incident, dirs)
    (folder / 'session.json').write_text(meta)
    run = FakeRun()
    with pytest.raises(SessionError, match='could not be read'):
        continue_session(folder.name, 'why?', CONFIG, 'pydantic', run=run, **dirs)
    assert run.calls == []


@pytest.mark.parametrize('bad', [
    [{'role': 'tool', 'content': 3, 'tool_call_id': 'c1'}],
    [{'role': 'tool', 'content': 'x'}],
    [{'role': 'user', 'content': {'not': 'text'}}],
])
def test_raw_messages_with_bad_content_is_a_session_error(incident, dirs, bad):
    """Review fix: these passed the check and then crashed mid-run."""
    _, folder = saved(incident, dirs, loop='raw')
    (folder / 'messages.json').write_text(json.dumps(bad))
    run = FakeRun()
    with pytest.raises(SessionError, match='could not be read'):
        continue_session(folder.name, 'why?', CONFIG, 'raw', run=run, **dirs)
    assert run.calls == []
