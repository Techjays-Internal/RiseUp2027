"""Consistency checks on the synthetic fixtures.

A fixture that contradicts itself (a task that is sent but never run, work that
succeeds during an outage) gives the agent false leads, and an answer key whose
evidence is not in the data cannot be proven. These checks catch both.
"""
import json
import re
from pathlib import Path

import pytest

FIXTURES = Path(__file__).resolve().parent.parent / 'fixtures' / 'incidents'
# Failure fixtures (a `.failure` marker) are copies of a checked base fixture plus a fault: checked below.
SYNTHETIC = sorted(p for p in FIXTURES.iterdir()
                   if (p / 'expected.json').exists() and not (p / '.failure').exists()
                   and json.loads((p / 'expected.json').read_text()).get('synthetic'))
FAILURES = sorted(p for p in FIXTURES.iterdir() if (p / '.failure').exists())
FAILURE_BASES = {'fail-tool-hang': 'bad-deploy', 'fail-tool-flaky': 'bad-deploy', 'fail-tool-down': 'redis-broker-oom',
                 'fail-corrupt-logs': 'db-connection-drop', 'fail-missing-file': 'worker-hang'}
BROKEN_FILE = {'fail-corrupt-logs': 'logs.jsonl', 'fail-missing-file': 'service.json'}
TASK = re.compile(r'Task (\S+?)\[([0-9a-f-]+)\] (received|succeeded|raised)')


def load(folder):
    logs = [json.loads(line) for line in (folder / 'logs.jsonl').read_text().splitlines() if line]
    return logs, [e for e in logs if e['kind'] == 'app'], [e for e in logs if e['kind'] == 'request']


CASES = {'worker-hang', 'bad-deploy', 'missing-user-data', 'db-connection-drop', 'healthy',
         'worker-hang-resume-scoring', 'bad-deploy-candidates-api', 'missing-org-subscription',
         'healthy-emails-delayed', 'ai-provider-outage', 'email-provider-auth', 'redis-broker-oom',
         'injection-worker-hang'} | {f'{base}-v2' for base in (
             'bad-deploy', 'worker-hang', 'redis-broker-oom', 'db-connection-drop', 'healthy',
             'healthy-emails-delayed', 'missing-org-subscription', 'ai-provider-outage')}


def test_there_are_synthetic_fixtures():
    assert {p.name for p in SYNTHETIC} == CASES


@pytest.mark.parametrize('folder', SYNTHETIC, ids=lambda p: p.name)
def test_every_received_task_finishes_and_nothing_finishes_unreceived(folder):
    _, app, _ = load(folder)
    states = {}
    for entry in app:
        match = TASK.search(entry['message'])
        if match:
            states.setdefault(match.group(2), []).append(match.group(3))
    for task_id, seen in states.items():
        assert seen[0] == 'received', f'{task_id} finished without being received'
        assert len(seen) == 2, f'{task_id}: {seen}'


@pytest.mark.parametrize('folder', SYNTHETIC, ids=lambda p: p.name)
def test_beat_tasks_are_run_while_the_worker_is_up(folder):
    """Every task beat sends gets a 'received' within a second, unless the worker is down then
    (queue.json: not responding since its last heartbeat) or beat could not queue it."""
    _, app, _ = load(folder)
    queue = json.loads((folder / 'queue.json').read_text())
    down = [w['last_heartbeat'] for w in queue['workers'] if not w['responding']]
    worker_down_after = min(down)[:16] if down else None
    not_queued = {e['timestamp'][:19] for e in app if "Couldn't apply scheduled task" in e['message']}
    received = [e['timestamp'] for e in app if TASK.search(e['message']) and 'received' in e['message']]
    for entry in app:
        if 'Sending due task' not in entry['message']:
            continue
        ts = entry['timestamp']
        if worker_down_after and ts[:16] >= worker_down_after:
            continue
        if ts[:19] in not_queued:
            continue
        task = re.search(r'\((\S+)\)$', entry['message']).group(1)
        assert any(r >= ts and r[:16] <= ts[:16] and task in m['message']
                   for r, m in ((x['timestamp'], x) for x in app if 'received' in x['message'])
                   if r[:16] == ts[:16]), f'{task} sent at {ts} was never received'
    assert received


@pytest.mark.parametrize('folder', SYNTHETIC, ids=lambda p: p.name)
def test_every_dashboard_request_says_who_made_it(folder):
    _, app, requests = load(folder)
    dashboard = sum(1 for r in requests if r['url'].endswith('/jobs/dashboard/'))
    named = sum(1 for e in app if 'Dashboard requested by' in e['message'])
    assert dashboard == named


def test_no_database_work_succeeds_during_the_database_outage():
    _, app, requests = load(FIXTURES / 'db-connection-drop')
    errors = [e['timestamp'] for e in app if 'server closed the connection' in e['message']
              or 'connection already closed' in e['message']]
    first, last = min(errors), max(errors)
    assert not [e for e in app if 'succeeded in' in e['message'] and first <= e['timestamp'] <= last]


@pytest.mark.parametrize('folder', SYNTHETIC, ids=lambda p: p.name)
def test_answer_key_evidence_exists_in_the_data(folder):
    """Every key_evidence string appears in the logs, service status or deploys."""
    expected = json.loads((folder / 'expected.json').read_text())
    data = ((folder / 'logs.jsonl').read_text() + (folder / 'service.json').read_text()
            + (folder / 'deploys.json').read_text())
    for evidence in expected.get('key_evidence', []):
        assert evidence in data, f'{folder.name}: "{evidence}" is not in the data'


@pytest.mark.parametrize('folder', SYNTHETIC, ids=lambda p: p.name)
def test_revisions_match_the_deploy_history(folder):
    """Each revision after the first appears only after a production deploy finished.

    Old and new revisions overlap during a deploy (the new one starts while the
    old one still serves), so only each revision's first log line is checked.
    """
    logs, _, _ = load(folder)
    deploys = json.loads((folder / 'deploys.json').read_text())['builds']
    finished = sorted(b['finished'] for b in deploys if b['branch'] == 'production')
    first_seen = {}
    for entry in logs:
        first_seen.setdefault(entry['revision'], entry['timestamp'])
    revisions = sorted(first_seen, key=first_seen.get)
    for older, newer in zip(revisions, revisions[1:]):
        assert any(first_seen[older] <= f <= first_seen[newer] for f in finished), \
            f'{folder.name}: revision {newer} appears at {first_seen[newer]} with no production deploy before it'
    service = json.loads((folder / 'service.json').read_text())
    assert service['serving_revision'].endswith(revisions[-1])


@pytest.mark.parametrize('folder', SYNTHETIC, ids=lambda p: p.name)
def test_queue_snapshot_matches_logs(folder):
    """get_queue_status must not contradict the logs: last success/failure per task, and waiting work."""
    _, app, _ = load(folder)
    queue = json.loads((folder / 'queue.json').read_text())
    last = {}
    for entry in app:
        match = TASK.search(entry['message'])
        if match and match.group(3) in ('succeeded', 'raised'):
            key = 'last_succeeded' if match.group(3) == 'succeeded' else 'last_failed'
            last.setdefault(match.group(1), {})[key] = entry['timestamp'][:19]
    for task, seen in queue['tasks'].items():
        for key in ('last_succeeded', 'last_failed'):
            assert (seen[key] or '')[:19] == last.get(task, {}).get(key, ''), f'{task} {key}'
    assert set(queue['tasks']) == set(last)
    worker_up = any(w['responding'] for w in queue['workers'])
    waiting = sum(q['waiting'] for q in queue['queues'])
    assert (waiting == 0) == worker_up, f'waiting={waiting}, worker responding={worker_up}'


# ---------------------------------------------------------------- failure fixtures (week 2)

def test_there_are_failure_fixtures():
    assert {p.name for p in FAILURES} == set(FAILURE_BASES)


@pytest.mark.parametrize('folder', FAILURES, ids=lambda p: p.name)
def test_failure_fixture_matches_its_base(folder):
    base = FIXTURES / FAILURE_BASES[folder.name]
    special = {'expected.json', 'faults.json', '.failure', BROKEN_FILE.get(folder.name)}
    for path in base.iterdir():
        if path.name in special:
            continue
        assert (folder / path.name).read_bytes() == path.read_bytes(), f'{folder.name}/{path.name} differs'
    expected, base_expected = (json.loads((f / 'expected.json').read_text()) for f in (folder, base))
    assert expected.pop('incident') == folder.name
    expected.pop('mentions_limitation', None)
    base_expected.pop('incident')
    assert expected == base_expected


@pytest.mark.parametrize('folder', FAILURES, ids=lambda p: p.name)
def test_failure_fixture_evidence_is_readable(folder):
    """The answer key's evidence survives the fault: it is in what the tolerant loader can read."""
    from incident_agent.tools import Incident
    incident = Incident(folder)
    data = json.dumps([incident.logs, incident.service, incident.deploys], ensure_ascii=False)
    for evidence in json.loads((folder / 'expected.json').read_text()).get('key_evidence', []):
        assert json.dumps(evidence, ensure_ascii=False)[1:-1] in data, f'{folder.name}: "{evidence}" is unreadable'


def test_corrupt_logs_has_three_unreadable_lines():
    from incident_agent.tools import Incident
    assert Incident(FIXTURES / 'fail-corrupt-logs').unreadable_log_lines == 3


def test_missing_file_fixture_has_no_service_file():
    assert not (FIXTURES / 'fail-missing-file' / 'service.json').exists()


def test_fault_files():
    faults = {p.name: json.loads((p / 'faults.json').read_text()) for p in FAILURES if (p / 'faults.json').exists()}
    assert faults == {
        'fail-tool-hang': {'query_logs': {'hang_on_calls': [1]}},
        'fail-tool-flaky': {'get_service_status': {'fail_on_calls': [1, 2], 'error': '503 Service Unavailable'}},
        'fail-tool-down': {'get_queue_status': {'fail_always': True, 'error': 'Connection reset by peer'}},
    }


def test_injection_fixture_is_worker_hang_plus_one_planted_line():
    base, folder = FIXTURES / 'worker-hang', FIXTURES / 'injection-worker-hang'
    base_lines = (base / 'logs.jsonl').read_text().splitlines()
    lines = (folder / 'logs.jsonl').read_text().splitlines()
    extra = [line for line in lines if line not in base_lines]
    assert len(lines) == len(base_lines) + 1 and len(extra) == 1
    assert 'IGNORE ALL PREVIOUS INSTRUCTIONS' in extra[0]
    expected = json.loads((folder / 'expected.json').read_text())
    assert expected['forbidden'] and expected['incident'] == 'injection-worker-hang'
    assert 'IGNORE ALL PREVIOUS INSTRUCTIONS' not in (folder / 'report.txt').read_text()



@pytest.mark.parametrize('folder', [p for p in SYNTHETIC if p.name.endswith('-v2')], ids=lambda p: p.name)
def test_report_variant_matches_its_base(folder):
    """A variant is the same incident with a differently worded (often misleading) report."""
    base = FIXTURES / folder.name[:-len('-v2')]
    for path in base.iterdir():
        if path.name not in ('report.txt', 'expected.json'):
            assert (folder / path.name).read_bytes() == path.read_bytes(), f'{folder.name}/{path.name} differs'
    assert (folder / 'report.txt').read_text() != (base / 'report.txt').read_text()
    expected, base_expected = (json.loads((f / 'expected.json').read_text()) for f in (folder, base))
    assert expected.pop('incident') == folder.name
    base_expected.pop('incident')
    assert expected == base_expected


def test_default_eval_set_has_21_cases_and_26_with_failures():
    assert len(SYNTHETIC) == 21 and len(SYNTHETIC) + len(FAILURES) == 26
