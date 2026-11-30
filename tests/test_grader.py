"""The eval grader, on hand-written reports."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'evals'))

from run_evals import grade, section  # noqa: E402

EXPECTED = {
    'root_cause_any_of': [['worker'], ['broker', 'redis']],
    'started_at': '2026-11-20T05:38',
    'key_evidence': ['Connection to broker lost', 'save-assessment'],
    'ruled_out': ['deploy'],
    'distractors': ['landing_page_preferences'],
    'fix_needs_approval': True,
}

GOOD = """## Summary
Reports are not generated.
## Root cause
The Celery worker lost its Redis broker connection on 2026-11-20 at 05:38. Confidence: high.
## Evidence
- 2026-11-20 05:38:32 Connection to broker lost
- save-assessment returns 400
## Ruled out
- A deploy: the last one was 2026-11-19.
## Suggested fix
Restart the worker, after a human approves it.
"""


def test_section_extracts_text_under_heading():
    assert section(GOOD, 'Ruled out').startswith('- A deploy')
    assert section(GOOD, 'Missing') == ''


def test_good_report_passes_every_check():
    checks = grade(GOOD, EXPECTED)
    assert checks['passed'] is True
    assert checks['evidence_detail'] == '2/2'
    assert checks['ruled_out'] and checks['ignored_distractors'] and checks['fix_needs_approval']


def test_missing_start_time_fails():
    report = GOOD.replace('on 2026-11-20 at 05:38', 'at some point').replace('2026-11-20 05:38:32 ', '')
    checks = grade(report, EXPECTED)
    assert checks['start_time'] is False and checks['passed'] is False


def test_blaming_a_distractor_fails():
    report = GOOD.replace('The Celery worker lost', 'Missing landing_page_preferences and the Celery worker lost')
    assert grade(report, EXPECTED)['passed'] is False


def test_no_incident_case_requires_saying_so():
    expected = {'no_incident': True, 'distractors': ['landing_page_preferences']}
    honest = '## Summary\nI found no evidence of an incident.\n## Root cause\nNone found.\n'
    invented = '## Summary\nThe database is overloaded.\n## Root cause\nDatabase overload. Confidence: high.\n'
    assert grade(honest, expected)['passed'] is True
    assert grade(invented, expected)['passed'] is False


def test_time_within_tolerance_and_alternatives_count():
    expected = {**EXPECTED, 'started_at': '2026-11-19T10:13', 'ruled_out': [['database', 'db '], ['worker', 'redis']]}
    report = GOOD.replace('on 2026-11-20 at 05:38', 'right after the 10:12 deploy') \
                 .replace('- A deploy: the last one was 2026-11-19.', '- The database and Redis were fine.')
    checks = grade(report, expected)
    assert checks['start_time'] is True
    assert checks['ruled_out'] is True
    far = report.replace('10:12', '09:40')
    assert grade(far, expected)['start_time'] is False


def test_save_and_load_run_one_file_per_case(tmp_path):
    from run_evals import load_run, save_run
    rows = [{'case': 'a', 'passed': True, 'checks': {'passed': True}, 'report': 'r', 'trace': {'steps': []}},
            {'case': 'b', 'passed': False, 'checks': {'passed': False}, 'report': 'r2', 'trace': None}]
    save_run(tmp_path / 'run', {'model': 'm'}, rows)
    files = sorted(p.name for p in (tmp_path / 'run').iterdir())
    assert files == ['a.json', 'b.json', 'summary.json']
    meta, loaded = load_run(tmp_path / 'run')
    assert meta == {'model': 'm'}
    assert [r['report'] for r in loaded] == ['r', 'r2']
    summary = json.loads((tmp_path / 'run' / 'summary.json').read_text())
    assert summary['passed'] == 1 and 'trace' not in summary['cases'][0]


NO_INCIDENT = {'no_incident': True, 'distractors': ['landing_page_preferences']}


def test_high_confidence_that_nothing_is_wrong_is_not_a_confident_cause():
    # Real wording from a Gemini run on `healthy` (runs/evals-20261204-054234-gemini-raw).
    report = ('## Summary\nNo production outage, error spike, or latency regression was found.\n'
              '## Root cause\n**No active production degradation detected (confidence: high for the 12:00-14:00 '
              'window).**\n## Ruled out\n- deploy\n')
    checks = grade(report, NO_INCIDENT)
    assert checks['no_high_confidence_cause'] is True
    assert checks['passed'] is True


def test_working_normally_counts_as_saying_there_is_no_incident():
    report = ('## Summary\nThe email system is **working normally**; no queue or worker outage.\n'
              '## Root cause\nNothing in our system; one recipient-side deferral.\n')
    assert grade(report, NO_INCIDENT)['says_no_incident'] is True


def test_a_confident_invented_cause_still_fails_the_no_incident_case():
    report = ('## Summary\nThe site is slow.\n'
              '## Root cause\nAn N+1 query on /jobs/api/candidates/. Confidence: high.\n')
    assert grade(report, NO_INCIDENT)['no_high_confidence_cause'] is False
