"""run.py: an investigation saves a session; --continue asks a follow-up on it (fake runner, no network)."""
import shutil
from pathlib import Path

import pytest

import run
from incident_agent import session
from incident_agent.llm import load_config
from incident_agent.loop import Trace
from tests.test_loop import incident  # noqa: F401  (pytest fixture)

REPO = Path(__file__).resolve().parent.parent


def fake_run(config, loop, incident, report=None, max_steps=15, history=None):
    trace = Trace(incident=incident.path.name, backend=config.backend, model=config.model, max_steps=max_steps,
                  started=0, stop_reason='answered', cost_usd=0.02,
                  report='Because the revision did not change.' if history else '## Summary\nWorker hang.',
                  kind='follow-up' if history else 'investigation', question=report or incident.report)
    trace.conversation = '[]'
    return trace


@pytest.fixture
def workdir(incident, tmp_path, monkeypatch):
    work = tmp_path / 'work'
    shutil.copytree(incident.path, work / 'tiny')
    monkeypatch.chdir(work)
    monkeypatch.setattr(run, 'load_dotenv', lambda: None)
    monkeypatch.setattr(run, 'load_config', lambda: load_config({}))
    monkeypatch.setattr(run, 'load_agent_loop', lambda: 'pydantic')
    monkeypatch.setattr(run, 'run_investigation', fake_run)
    monkeypatch.setattr(session, 'run_investigation', fake_run)
    return work


def _session_id(work: Path) -> str:
    return next((work / 'sessions').iterdir()).name


def test_run_saves_a_session_and_prints_the_hint(workdir, capsys):
    assert run.main(['tiny']) == 0
    out = capsys.readouterr().out
    sid = _session_id(workdir)
    assert (workdir / 'sessions' / sid / 'session.json').exists()
    assert f'run.py --continue {sid} ' in out


def test_continue_prints_answer_and_costs(workdir, capsys, monkeypatch):
    monkeypatch.setattr(session, 'run_investigation', fake_run)
    run.main(['tiny'])
    sid = _session_id(workdir)
    capsys.readouterr()
    assert run.main(['--continue', sid, 'why not a deploy?']) == 0
    out = capsys.readouterr().out
    assert 'Because the revision did not change.' in out
    assert 'session so far $0.0400' in out


def test_continue_error_exits_2(workdir, capsys):
    assert run.main(['--continue', 'nope', 'why?']) == 2
    out = capsys.readouterr().out
    assert out.startswith('Session error:') and 'Traceback' not in out


def test_incident_is_required_without_continue(workdir):
    with pytest.raises(SystemExit):
        run.main([])


def test_sessions_are_gitignored():
    assert 'sessions/' in (REPO / '.gitignore').read_text().splitlines()
