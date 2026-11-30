"""Read-only investigation tools, backed by a recorded incident in fixtures/.

Three tools:
- query_logs: search the service logs
- get_service_status: the serving revision, its settings and recent deploys
- get_queue_status: the Celery/Redis queue: broker, workers, waiting tasks, last run per task

Each tool returns a JSON-serialisable dict. Results are kept small on purpose:
the model sees at most ``limit`` log entries, plus how many matched in total.
"""
import json
from pathlib import Path
from typing import Any, Dict, List, Optional

SEVERITY_ORDER = ['DEFAULT', 'DEBUG', 'INFO', 'NOTICE', 'WARNING', 'ERROR', 'CRITICAL', 'ALERT', 'EMERGENCY']
MAX_LIMIT = 100
MAX_ENTRY_CHARS = 300


class ToolError(Exception):
    """A tool was called with arguments it cannot use. The message goes back to the model."""


class Incident:
    """A recorded incident: logs, service status, deploys, the report and a system map."""

    def __init__(self, path: Path):
        self.path = Path(path)
        self.report = (self.path / 'report.txt').read_text().strip()
        self.system_map = (self.path / 'system.md').read_text().strip()
        self.service = json.loads((self.path / 'service.json').read_text())
        self.deploys = json.loads((self.path / 'deploys.json').read_text())
        self.logs = [json.loads(line) for line in (self.path / 'logs.jsonl').read_text().splitlines() if line]
        queue = self.path / 'queue.json'
        self.queue = json.loads(queue.read_text()) if queue.exists() else None
        self.coverage = _coverage(self.logs)


def _coverage(logs: List[Dict], gap_hours: float = 6) -> List[Dict[str, str]]:
    """The time windows the recording covers (a gap over ``gap_hours`` starts a new window)."""
    from datetime import datetime

    def parse(ts):
        return datetime.fromisoformat(ts.replace('Z', '+00:00'))

    windows = []
    for entry in logs:
        ts = entry['timestamp']
        if windows and (parse(ts) - parse(windows[-1]['to'])).total_seconds() <= gap_hours * 3600:
            windows[-1]['to'] = ts
        else:
            windows.append({'from': ts, 'to': ts})
    return windows


def _condense(message: str) -> str:
    """A multi-line traceback as one line: its first line, the last app frame and the error."""
    lines = [line for line in message.splitlines() if line.strip()]
    if len(lines) <= 2 or not lines[0].startswith('Traceback'):
        return ' | '.join(line.strip() for line in lines)
    frames = [line.strip() for line in lines if line.strip().startswith('File "')]
    app_frames = [f for f in frames if 'site-packages' not in f and '/lib/python' not in f]
    frame = (app_frames or frames or [''])[-1]
    error = next((line.strip() for line in reversed(lines) if not line.startswith((' ', '\t'))), lines[-1])
    return f'Traceback … {frame} … {error}'


def _revision(entry: Dict) -> str:
    revision = entry.get('revision') or ''
    parts = revision.split('-')
    short = next((p for p in parts if p.isdigit()), revision)
    return f'[{short}] ' if short else ''


def _render(entry: Dict) -> str:
    ts = entry['timestamp'][:23] + 'Z'
    prefix = f"{ts} {entry['severity']} {_revision(entry)}"
    if entry['kind'] == 'request':
        line = f"{prefix}REQUEST {entry['method']} {entry['url']} -> {entry['status']}"
        if entry.get('latency_ms') is not None:
            line += f" ({entry['latency_ms']} ms)"
    else:
        line = f"{prefix}{_condense(entry['message'])}"
    if len(line) > MAX_ENTRY_CHARS:
        line = line[:MAX_ENTRY_CHARS] + ' …'
    return line


def query_logs(incident: Incident, contains: Optional[str] = None, start: Optional[str] = None,
               end: Optional[str] = None, min_severity: Optional[str] = None, kind: Optional[str] = None,
               newest_first: bool = False, limit: int = 20) -> Dict[str, Any]:
    if kind not in (None, 'app', 'request'):
        raise ToolError("kind must be 'app', 'request' or omitted")
    if min_severity is not None:
        min_severity = min_severity.upper()
        if min_severity not in SEVERITY_ORDER:
            raise ToolError(f'min_severity must be one of {", ".join(SEVERITY_ORDER)}')
    if not isinstance(limit, int) or limit < 1:
        raise ToolError('limit must be a positive integer')
    limit = min(limit, MAX_LIMIT)
    terms = [t.strip().lower() for t in contains.split('|')] if contains else []
    floor = SEVERITY_ORDER.index(min_severity) if min_severity else 0

    matches = []
    for entry in incident.logs:
        ts = entry['timestamp']
        if (start and ts < start) or (end and ts > end):
            continue
        if kind and entry['kind'] != kind:
            continue
        severity = entry.get('severity')
        if floor and (SEVERITY_ORDER.index(severity) if severity in SEVERITY_ORDER else 0) < floor:
            continue
        if terms:
            text = (entry.get('message') or f"{entry.get('method')} {entry.get('url')} {entry.get('status')}").lower()
            if not any(term in text for term in terms):
                continue
        matches.append(entry)

    if newest_first:
        matches.reverse()
    shown = matches[:limit]
    result = {
        'total_matches': len(matches),
        'returned': len(shown),
        'entries': [_render(e) for e in shown],
        'log_coverage': incident.coverage,
    }
    hidden = matches[limit:]
    if hidden:
        result['note'] = _hidden_note(shown, hidden, newest_first)
    return result


def _hidden_note(shown: List[Dict], hidden: List[Dict], newest_first: bool) -> str:
    """Tells the model what the cap left out, so it can look there instead of assuming nothing happened."""
    def span(entries):
        times = sorted(e['timestamp'][:19] + 'Z' for e in entries)
        return f'{times[0]} to {times[-1]}'

    order = 'newest' if newest_first else 'oldest'
    other = 'oldest' if newest_first else 'newest'
    return (f'Showing the {order} {len(shown)} of {len(shown) + len(hidden)} matches ({span(shown)}). '
            f'{len(hidden)} more matches are NOT shown ({span(hidden)}). '
            f'To see the {other} ones, set newest_first={str(not newest_first).lower()}, '
            f'or narrow start/end to that period.')


def get_service_status(incident: Incident) -> Dict[str, Any]:
    return {'service': incident.service, 'recent_deploys': incident.deploys}


def get_queue_status(incident: Incident) -> Dict[str, Any]:
    if incident.queue is None:
        raise ToolError('This incident has no queue snapshot (queue.json); use query_logs for worker activity')
    return incident.queue


TOOL_SCHEMAS = [
    {
        'type': 'function',
        'function': {
            'name': 'query_logs',
            'description': (
                'Search the production service logs (app log lines and HTTP requests). '
                'Returns matching entries oldest first (or newest first), the total number of matches, '
                'and the time windows the logs cover. Use narrow filters: results are capped.'),
            'parameters': {
                'type': 'object',
                'properties': {
                    'contains': {'type': 'string', 'description': (
                        'Case-insensitive text to match in the message or request URL. '
                        "Separate alternatives with '|', e.g. 'broker|redis'.")},
                    'start': {'type': 'string', 'description': 'ISO 8601 UTC start, e.g. 2026-11-25T10:00:00Z'},
                    'end': {'type': 'string', 'description': 'ISO 8601 UTC end'},
                    'min_severity': {'type': 'string', 'enum': ['DEBUG', 'INFO', 'WARNING', 'ERROR', 'CRITICAL']},
                    'kind': {'type': 'string', 'enum': ['app', 'request'],
                             'description': "'app' for log lines, 'request' for HTTP requests"},
                    'newest_first': {'type': 'boolean', 'description': 'Return the most recent matches first'},
                    'limit': {'type': 'integer', 'description': f'Max entries to return (1-{MAX_LIMIT}, default 20)'},
                },
                'additionalProperties': False,
            },
        },
    },
    {
        'type': 'function',
        'function': {
            'name': 'get_service_status',
            'description': ('The production service: serving revision, commit, instance count, resource '
                            'settings, dependencies, and recent deploys of production and staging.'),
            'parameters': {'type': 'object', 'properties': {}, 'additionalProperties': False},
        },
    },
    {
        'type': 'function',
        'function': {
            'name': 'get_queue_status',
            'description': ('The Celery task queue right now (at the time of the report): whether the Redis broker is '
                            'reachable, whether each worker responds and its last heartbeat, how many tasks are '
                            'waiting (by task name), and when each task last succeeded or failed.'),
            'parameters': {'type': 'object', 'properties': {}, 'additionalProperties': False},
        },
    },
]

TOOLS = {'query_logs': query_logs, 'get_service_status': get_service_status, 'get_queue_status': get_queue_status}


def run_tool(incident: Incident, name: str, arguments: Dict[str, Any]) -> Dict[str, Any]:
    """Runs a tool by name. Raises ToolError for unknown tools or bad arguments."""
    if name not in TOOLS:
        raise ToolError(f'Unknown tool {name!r}. Available: {", ".join(TOOLS)}')
    if not isinstance(arguments, dict):
        raise ToolError('Arguments must be a JSON object')
    try:
        return TOOLS[name](incident, **arguments)
    except TypeError as exc:  # unexpected or missing argument names
        raise ToolError(f'Bad arguments for {name}: {exc}') from exc
