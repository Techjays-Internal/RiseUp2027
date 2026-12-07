"""Saved investigations ("sessions"), so an engineer can ask follow-up questions later.

    sessions/<session-id>/
      session.json     who made it (incident, backend, model, loop) and one turn per run
      messages.json    the whole conversation, in the loop's own format (trace.conversation)

``<session-id>`` is the investigation trace's name, e.g. ``worker-hang-20261211-103000``.

A follow-up loads the conversation, asks the question with the same loop, and saves it again.
It must run on the backend, model and loop that made the session: the two loops store messages
differently, and a Gemini conversation carries signatures only Gemini accepts. Anything that
can't be continued raises ``SessionError`` with a one-line message, never a traceback.

Sessions hold log excerpts, so ``sessions/`` is gitignored (like ``traces/``).
"""
import json
import os
import tempfile
import time
from pathlib import Path
from typing import Callable, Optional, Tuple

from incident_agent.runner import run_investigation
from incident_agent.tools import Incident

SESSIONS_DIR = Path('sessions')
TRACES_DIR = Path('traces')
FOLLOW_UP_MAX_STEPS = 8


class SessionError(Exception):
    """A session that can't be loaded or continued. The message says why and what to do."""


def _write_atomic(path: Path, text: str) -> None:
    """Write via a temp file in the same folder, then rename: a crash never leaves a half-written file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f'.{path.name}.', suffix='.tmp')
    try:
        with os.fdopen(fd, 'w') as handle:
            handle.write(text)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def _turn(trace, trace_path: Path) -> dict:
    return {'kind': trace.kind, 'question': trace.question, 'trace': str(trace_path),
            'cost_usd': trace.cost_usd, 'stop_reason': trace.stop_reason}


def save_investigation(trace, incident_arg: str, config, loop: str, trace_path: Path,
                       sessions_dir: Path = SESSIONS_DIR) -> Path:
    """Saves a finished investigation as a new session; returns its folder."""
    folder = Path(sessions_dir) / Path(trace_path).stem
    trace.session_id = folder.name
    meta = {'id': folder.name, 'incident': incident_arg, 'backend': config.backend, 'model': config.model,
            'loop': loop, 'created': time.strftime('%Y-%m-%dT%H:%M:%S'), 'turns': [_turn(trace, trace_path)]}
    _write_atomic(folder / 'messages.json', trace.conversation or '[]')
    _write_atomic(folder / 'session.json', json.dumps(meta, indent=2, ensure_ascii=False))
    return folder


def load_session(ref: str, sessions_dir: Path = SESSIONS_DIR) -> Tuple[Path, dict, str]:
    """(folder, meta, messages text). ``ref`` is a session id or its folder path."""
    candidates = [Path(ref), Path(sessions_dir) / ref]
    folder = next((c for c in candidates if (c / 'session.json').exists()), None)
    if folder is None:
        raise SessionError(f"No session '{ref}' in {sessions_dir}/. Use the id that run.py printed "
                           '(the folder name under sessions/).')
    try:
        meta = json.loads((folder / 'session.json').read_text())
        messages = (folder / 'messages.json').read_text()
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise SessionError(f'Session {folder.name} could not be read ({type(exc).__name__}: {exc}).') from exc
    if not isinstance(meta, dict) or not isinstance(meta.get('turns'), list):
        raise SessionError(f'Session {folder.name} could not be read (session.json has no list of turns).')
    return folder, meta, messages


def check_compatible(meta: dict, config, loop: str) -> None:
    made = (meta.get('backend'), meta.get('model'), meta.get('loop'))
    if made != (config.backend, config.model, loop):
        raise SessionError(
            f"This session was made with {made[0]}/{made[1]}, loop={made[2]}; .env now gives "
            f"{config.backend}/{config.model}, loop={loop}. Set LLM_BACKEND, the model and AGENT_LOOP to match.")


def _check_messages(folder: Path, loop: str, messages: str) -> None:
    """The saved conversation parses in the loop's own format (a hand-edited file fails here, not mid-run)."""
    try:
        if loop == 'pydantic':
            from pydantic_ai.messages import ModelMessagesTypeAdapter
            ModelMessagesTypeAdapter.validate_json(messages)
        else:
            data = json.loads(messages)
            if not isinstance(data, list) or not all(_is_chat_message(m) for m in data):
                raise ValueError('not a list of chat messages')
    except ValueError as exc:   # JSONDecodeError and pydantic's ValidationError are ValueErrors
        first_line = str(exc).splitlines()[0] if str(exc) else type(exc).__name__
        raise SessionError(f'Session {folder.name} could not be read (messages.json: {first_line}).') from exc


def _is_chat_message(message) -> bool:
    """An OpenAI-format message the raw loop can send again: a role, text (or no) content, and a tool
    result names the call it answers."""
    if not isinstance(message, dict) or not isinstance(message.get('role'), str):
        return False
    content = message.get('content')
    if content is not None and not isinstance(content, str):
        return False
    if message['role'] == 'tool':
        return isinstance(content, str) and isinstance(message.get('tool_call_id'), str)
    return True


def session_cost(meta: dict) -> Optional[float]:
    """Dollars spent on the session so far; turns with an unknown cost are left out (None if all are)."""
    costs = [t.get('cost_usd') for t in meta.get('turns', []) if t.get('cost_usd') is not None]
    return sum(costs) if costs else None


def continue_session(ref: str, question: str, config, loop: str, max_steps: int = FOLLOW_UP_MAX_STEPS,
                     sessions_dir: Path = SESSIONS_DIR, traces_dir: Path = TRACES_DIR,
                     run: Optional[Callable] = None) -> Tuple[object, Path]:
    """Asks a follow-up question on a saved session; saves the answer into it. Returns (trace, trace path)."""
    folder, meta, messages = load_session(ref, sessions_dir)
    check_compatible(meta, config, loop)
    incident_path = Path(meta.get('incident', ''))
    if not (incident_path / 'report.txt').exists():
        raise SessionError(f"The session's incident folder {incident_path} is missing; the follow-up needs it "
                           'for its tools.')
    _check_messages(folder, loop, messages)

    run = run or run_investigation   # looked up at call time, so it can be replaced
    trace = run(config, loop, Incident(incident_path), report=question, max_steps=max_steps, history=messages)
    trace.session_id = folder.name
    number = sum(1 for t in meta['turns'] if t.get('kind') == 'follow-up') + 1
    trace_path = Path(traces_dir) / f'{folder.name}-followup-{number}.json'
    # Order: the trace, then the conversation, then the index. A failure part-way leaves the session as it was
    # (the index still lists only the earlier turns) or, at worst, a new conversation the index doesn't count yet.
    _write_atomic(trace_path, trace.to_json())
    _write_atomic(folder / 'messages.json', trace.conversation or messages)
    meta['turns'].append(_turn(trace, trace_path))
    _write_atomic(folder / 'session.json', json.dumps(meta, indent=2, ensure_ascii=False))
    return trace, trace_path
