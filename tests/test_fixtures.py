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
SYNTHETIC = sorted(p for p in FIXTURES.iterdir()
                   if (p / 'expected.json').exists() and json.loads((p / 'expected.json').read_text()).get('synthetic'))
TASK = re.compile(r'Task (\S+?)\[([0-9a-f-]+)\] (received|succeeded|raised)')


def load(folder):
    logs = [json.loads(line) for line in (folder / 'logs.jsonl').read_text().splitlines() if line]
    return logs, [e for e in logs if e['kind'] == 'app'], [e for e in logs if e['kind'] == 'request']


CASES = {'worker-hang', 'bad-deploy', 'missing-user-data', 'db-connection-drop', 'healthy',
         'worker-hang-resume-scoring', 'bad-deploy-candidates-api', 'missing-org-subscription',
         'healthy-emails-delayed', 'ai-provider-outage', 'email-provider-auth', 'redis-broker-oom'}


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
