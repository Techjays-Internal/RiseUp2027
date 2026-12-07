"""Read-only investigation tools, backed by a recorded incident in fixtures/.

Three tools:
- query_logs: search the service logs
- get_service_status: the serving revision, its settings and recent deploys
- get_queue_status: the Celery/Redis queue: broker, workers, waiting tasks, last run per task

Each tool returns a JSON-serialisable dict. Results are kept small on purpose:
the model sees at most ``limit`` log entries, plus how many matched in total.
"""
import inspect
import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

SEVERITY_ORDER = ['DEFAULT', 'DEBUG', 'INFO', 'NOTICE', 'WARNING', 'ERROR', 'CRITICAL', 'ALERT', 'EMERGENCY']
MAX_LIMIT = 100
MAX_ENTRY_CHARS = 300


class ToolError(Exception):
    """A tool was called with arguments it cannot use. The message goes back to the model."""


class ToolUnavailable(ToolError):
    """The tool failed, not through the model's fault (data missing, service down). Not retried."""


class TransientToolError(ToolUnavailable):
    """A failure that may go away (connection reset, 503). The harness retries it with backoff."""


class ToolTimeout(ToolUnavailable):
    """The tool took longer than the timeout. Not retried: the model should narrow the query."""


REQUIRED_LOG_KEYS = ('timestamp', 'severity', 'kind')
KIND_FIELDS = {'app': ('message',), 'request': ('method', 'url', 'status')}
LOGS_UNAVAILABLE = ('The logs are unavailable (logs.jsonl could not be read). Use get_service_status and '
                    'get_queue_status, and say in the report that logs could not be checked.')


def _read_optional(path: Path) -> Tuple[Optional[Any], Optional[str]]:
    """(data, None), or (None, '<file> could not be read (<reason>)') when missing or invalid."""
    if not path.exists():
        return None, f'{path.name} could not be read (missing)'
    try:
        return json.loads(path.read_text()), None
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        return None, f'{path.name} could not be read ({type(exc).__name__}: {exc})'


def _read_logs(path: Path) -> Tuple[Optional[List[Dict]], int]:
    """Log entries and the number of lines skipped (bad JSON, not an object, or missing a required key)."""
    if not path.exists():
        return None, 0
    logs, unreadable = [], 0
    for line in path.read_text().splitlines():
        if not line.strip():
            continue
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            unreadable += 1
            continue
        if _is_usable(entry):
            logs.append(entry)
        else:
            unreadable += 1
    return logs, unreadable


def _is_usable(entry: Any) -> bool:
    """A log entry the tools can filter and show: an object with an aware ISO timestamp and the
    fields its kind needs. Anything else would crash the load (_coverage) or every query showing it."""
    from datetime import datetime
    if not isinstance(entry, dict) or not all(key in entry for key in REQUIRED_LOG_KEYS):
        return False
    timestamp = entry['timestamp']
    if not isinstance(timestamp, str) or 'T' not in timestamp:
        return False
    try:
        if datetime.fromisoformat(timestamp.replace('Z', '+00:00')).tzinfo is None:
            return False
    except ValueError:
        return False
    needed = KIND_FIELDS.get(entry['kind'])
    return needed is not None and all(entry.get(key) is not None for key in needed)


class Incident:
    """A recorded incident: logs, service status, deploys, the report and a system map."""

    def __init__(self, path: Path):
        self.path = Path(path)
        # Without a report and a system map there is no incident: these two must exist.
        self.report = (self.path / 'report.txt').read_text().strip()
        self.system_map = (self.path / 'system.md').read_text().strip()
        # Everything else may be missing or broken; the tool that needs it says so instead.
        self.load_errors: Dict[str, str] = {}
        self.service = self._optional('service.json')
        self.deploys = self._optional('deploys.json')
        self.logs, self.unreadable_log_lines = _read_logs(self.path / 'logs.jsonl')
        if self.logs is None:
            self.load_errors['logs.jsonl'] = 'logs.jsonl could not be read (missing)'
        queue = self.path / 'queue.json'
        self.queue = self._optional('queue.json') if queue.exists() else None
        self.coverage = _coverage(self.logs or [])
        # Injected failures for the failure fixtures (test infrastructure, like expected.json): only the
        # harness reads them, the model never sees them. An invalid faults.json is a broken fixture: fail loudly.
        faults = self.path / 'faults.json'
        self.faults: Dict[str, Dict] = json.loads(faults.read_text()) if faults.exists() else {}

    def _optional(self, name: str) -> Optional[Any]:
        data, error = _read_optional(self.path / name)
        if error:
            self.load_errors[name] = error
        return data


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
    if incident.logs is None:
        raise ToolUnavailable(LOGS_UNAVAILABLE)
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
    if incident.unreadable_log_lines:
        result['warning'] = (f'{incident.unreadable_log_lines} log lines could not be read and were skipped; '
                             'the logs may be incomplete.')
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
    """Whatever of service.json and deploys.json could be read; the rest is named under 'unavailable'."""
    errors = {key: incident.load_errors[name]
              for key, name in (('service', 'service.json'), ('recent_deploys', 'deploys.json'))
              if name in incident.load_errors}
    if len(errors) == 2:
        raise ToolUnavailable(f"The service status is unavailable: {errors['service']}; "
                              f"{errors['recent_deploys']}. Use query_logs for revisions and deploys.")
    result = {key: value for key, value in (('service', incident.service), ('recent_deploys', incident.deploys))
              if key not in errors}
    if errors:
        result['unavailable'] = errors
    return result


def get_queue_status(incident: Incident) -> Dict[str, Any]:
    if 'queue.json' in incident.load_errors:
        raise ToolUnavailable(f"The queue snapshot could not be read ({incident.load_errors['queue.json']}). "
                              'Use query_logs for worker and broker activity.')
    if incident.queue is None:
        raise ToolUnavailable('This incident has no queue snapshot (queue.json); use query_logs for worker activity')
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
    tool = TOOLS[name]
    try:   # check the argument names first: a TypeError raised *inside* the tool is the tool's bug, not the model's
        inspect.signature(tool).bind(incident, **arguments)
    except TypeError as exc:  # unexpected or missing argument names
        raise ToolError(f'Bad arguments for {name}: {exc}') from exc
    return tool(incident, **arguments)
