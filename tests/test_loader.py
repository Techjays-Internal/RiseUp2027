"""The incident loader tolerates bad data: a broken file or log line never stops the run."""
import json
from pathlib import Path

import pytest

from incident_agent.tools import (Incident, ToolUnavailable, get_queue_status, get_service_status,
                                  query_logs)

GOOD = {'timestamp': '2026-11-20T05:37:20Z', 'severity': 'INFO', 'kind': 'app', 'message': 'Task ok'}


def make(folder: Path, logs=None, skip=(), **files) -> Path:
    """A minimal incident folder; ``logs`` is a list of raw lines, ``files`` overrides file contents."""
    content = {
        'report.txt': 'Reports are missing.',
        'system.md': 'A Django app.',
        'service.json': json.dumps({'serving_revision': 'rev-1'}),
        'deploys.json': json.dumps({'builds': []}),
        'logs.jsonl': '\n'.join(logs if logs is not None else [json.dumps(GOOD)]) + '\n',
    }
    content.update({name.replace('_', '.'): text for name, text in files.items()})
    for name, text in content.items():
        if name not in skip:
            (folder / name).write_text(text)
    return folder


BROKEN = ['{not json', json.dumps({'severity': 'INFO', 'kind': 'app', 'message': 'x'}), '{"timestamp": "2026-']


def test_bad_log_lines_are_skipped_and_counted(tmp_path):
    incident = Incident(make(tmp_path, logs=[json.dumps(GOOD)] + BROKEN))
    assert len(incident.logs) == 1
    assert incident.unreadable_log_lines == 3


def test_query_logs_warns_about_skipped_lines(tmp_path):
    broken = Incident(make(tmp_path, logs=[json.dumps(GOOD)] + BROKEN))
    assert query_logs(broken)['warning'] == \
        '3 log lines could not be read and were skipped; the logs may be incomplete.'
    clean_dir = tmp_path / 'clean'
    clean_dir.mkdir()
    assert 'warning' not in query_logs(Incident(make(clean_dir)))


def test_non_object_log_lines_are_skipped(tmp_path):
    incident = Incident(make(tmp_path, logs=[json.dumps(GOOD), '[]', '"x"', '3']))
    assert incident.unreadable_log_lines == 3
    assert len(incident.logs) == 1


def test_empty_log_file_loads(tmp_path):
    incident = Incident(make(tmp_path, logs=[]))
    result = query_logs(incident)
    assert result['total_matches'] == 0
    assert result['log_coverage'] == []


def test_missing_log_file_makes_query_logs_unavailable(tmp_path):
    incident = Incident(make(tmp_path, skip={'logs.jsonl'}))
    with pytest.raises(ToolUnavailable, match='logs are unavailable'):
        query_logs(incident)


def test_missing_service_file_gives_partial_status(tmp_path):
    status = get_service_status(Incident(make(tmp_path, skip={'service.json'})))
    assert status['recent_deploys'] == {'builds': []}
    assert list(status['unavailable']) == ['service']
    assert 'service.json could not be read' in status['unavailable']['service']


def test_both_status_files_broken_raises(tmp_path):
    incident = Incident(make(tmp_path, skip={'service.json'}, deploys_json='{bad'))
    with pytest.raises(ToolUnavailable):
        get_service_status(incident)


def test_invalid_queue_file_raises(tmp_path):
    incident = Incident(make(tmp_path, queue_json='{bad'))
    with pytest.raises(ToolUnavailable, match='queue snapshot could not be read'):
        get_queue_status(incident)


def test_missing_queue_file_is_unavailable_with_todays_message(tmp_path):
    with pytest.raises(ToolUnavailable, match='no queue snapshot'):
        get_queue_status(Incident(make(tmp_path)))


def test_missing_report_still_fails(tmp_path):
    with pytest.raises(FileNotFoundError):
        Incident(make(tmp_path, skip={'report.txt'}))


def test_faults_are_loaded_but_not_required(tmp_path):
    assert Incident(make(tmp_path)).faults == {}
    faulty = tmp_path / 'faulty'
    faulty.mkdir()
    faults = {'query_logs': {'hang_on_calls': [1]}}
    assert Incident(make(faulty, faults_json=json.dumps(faults))).faults == faults


def test_bad_timestamps_are_skipped(tmp_path):
    """Review fix: a timestamp that isn't a timezone-aware ISO string used to crash the load."""
    bad = [dict(GOOD, timestamp=value) for value in (None, 'garbage', 123, '2026-11-20 05:37')]
    later = dict(GOOD, timestamp='2026-11-20T06:00:00Z')
    incident = Incident(make(tmp_path, logs=[json.dumps(GOOD)] + [json.dumps(b) for b in bad] + [json.dumps(later)]))
    assert incident.unreadable_log_lines == 4
    assert len(incident.logs) == 2


def test_entries_missing_their_fields_are_skipped(tmp_path):
    """Review fix: an app line without a message, or a request without url, used to break every query showing it."""
    no_message = {k: v for k, v in GOOD.items() if k != 'message'}
    no_url = {'timestamp': '2026-11-20T05:38:00Z', 'severity': 'INFO', 'kind': 'request', 'method': 'GET',
              'status': 200}
    incident = Incident(make(tmp_path, logs=[json.dumps(GOOD), json.dumps(no_message), json.dumps(no_url)]))
    assert incident.unreadable_log_lines == 2
    assert query_logs(incident)['total_matches'] == 1
