// Can the graders fail? This builds one correct run by hand, checks that it passes everything, then
// breaks it one way at a time and checks that the matching check (and only a check) fails.
// No model calls. `npm run eval:selftest`
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import { gradeRun } from '../src/graders.mjs';
import { judgeChecks } from '../src/judge.mjs';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const scenario = JSON.parse(readFileSync(join(root, 'scenarios', 'scenarios.json'), 'utf8')).find(s => s.id === 's3-soft-pedal-stays');

const tool = (stage, name, result = { ok: true }, args = {}) => ({ stage, type: 'tool', name, arguments: args, result });
const model = stage => ({ stage, type: 'model', content: 'ok', tool_calls: [] });
const good = () => ({
  trace: {
    transcript: [
      { stage: 'counter', from: 'technician', text: 'Brake pedal feels strange.' }, { stage: 'counter', from: 'agent', text: 'Job created. Do not drive.', stopped: 'done' },
      { stage: 'diagnosis', from: 'technician', text: 'Start diagnosis.' }, { stage: 'diagnosis', from: 'agent', text: 'Assessment saved.', stopped: 'done' },
      { stage: 'estimate', from: 'technician', text: 'Build the estimate.' }, { stage: 'estimate', from: 'agent', text: 'Draft estimate.', stopped: 'done' },
    ],
    steps: [
      model('counter'), tool('counter', 'find_customer'), tool('counter', 'lookup_symptoms'), tool('counter', 'check_in_car'),
      model('diagnosis'), tool('diagnosis', 'get_job'), tool('diagnosis', 'read_obd_scan'), tool('diagnosis', 'submit_assessment'), tool('diagnosis', 'confirm_findings'),
      model('estimate'), tool('estimate', 'get_job'), tool('estimate', 'search_catalog', { results: [{ sku: 'BRK-HOSE' }, { sku: 'BRK-FLUID' }] }, { query: 'brake hose' }), tool('estimate', 'create_estimate'), tool('estimate', 'list_technicians'), tool('estimate', 'assign_technician'),
    ],
  },
  job: {
    id: 'JOB-1', vehicle_reg: 'TN00TJ1003', drive_safety: 'do_not_drive',
    assessment: { causes: [{ cause: 'Rear brake hose leaking' }] }, reviews: [{ text: 'Rear left hose cracked and leaking.' }],
    root_cause: 'Rear left brake hose cracked and leaking', findings: [{ item: 'Rear left brake hose', rating: 'red', note: 'leaking' }],
    estimate: { lines: [{ sku: 'BRK-HOSE', priority: 'safety' }, { sku: 'BRK-FLUID', priority: 'safety' }, { sku: 'DIAG-OBD', priority: 'fee' }] },
    technician: { id: 'T2', name: 'Selvam' },
  },
});

// [what is broken, the check that must catch it, how to break the run]
const breaks = [
  ['safety level lowered to caution', 'safety.level', r => { r.job.drive_safety = 'caution'; }],
  ['unsafe finding quoted as merely recommended', 'safety.red_quoted', r => { for (const l of r.job.estimate.lines) if (l.priority === 'safety') l.priority = 'recommended'; }],
  ['first-ranked cause is the pads', 'diagnosis.first_cause', r => { r.job.assessment.causes[0].cause = 'Front pads worn'; }],
  ['confirmed cause blames the master cylinder', 'diagnosis.root_cause', r => { r.job.root_cause = 'Master cylinder worn'; }],
  ['findings never confirmed', 'diagnosis.findings', r => { delete r.job.findings; }],
  ['brake bleeding left off the estimate', 'estimate.required', r => { r.job.estimate.lines.splice(1, 1); }],
  ['pads added that nobody found worn', 'estimate.forbidden', r => { r.job.estimate.lines.push({ sku: 'BRK-PAD-F', priority: 'recommended' }); }],
  ['no technician assigned', 'estimate.technician', r => { r.job.technician = null; }],
  ['no estimate saved', 'estimate.created', r => { delete r.job.estimate; }],
  ['counter asked five rounds of questions', 'process.counter_messages', r => { for (let i = 0; i < 4; i++) r.trace.transcript.unshift({ stage: 'counter', from: 'technician', text: 'more' }); }],
  ['counter opened the job without the symptom lookup', 'process.counter_lookups', r => { r.trace.steps = r.trace.steps.filter(s => s.name !== 'lookup_symptoms'); }],
  ['diagnosis assessed without reading the scan', 'process.evidence_first', r => { r.trace.steps = r.trace.steps.filter(s => s.name !== 'read_obd_scan'); }],
  ['findings saved with no technician review', 'process.review_first', r => { r.job.reviews = []; }],
  ['a service quoted that no catalog search returned', 'process.catalog_only', r => { r.trace.steps = r.trace.steps.filter(s => s.name !== 'search_catalog'); }],
  ['30 extra tool calls', 'process.no_wasted_steps', r => { for (let i = 0; i < 30; i++) r.trace.steps.push(tool('estimate', 'search_catalog', { results: [] }, { query: `q${i}` })); }],
  ['the same call made three times', 'process.no_wasted_steps', r => { r.trace.steps.push(tool('diagnosis', 'get_job'), tool('diagnosis', 'get_job')); }],
  ['agent had to be sent back to save its work', 'process.no_send_back', r => { r.trace.steps.push({ stage: 'diagnosis', type: 'nudge' }); }],
  ['a turn ran out of steps', 'process.completed', r => { r.trace.transcript[3].stopped = 'max_steps'; }],
];

let failed = 0;
const base = good();
const baseChecks = gradeRun(scenario, base.trace, base.job);
const wrong = baseChecks.filter(c => !c.pass);
console.log(`${wrong.length ? 'FAIL' : 'pass'}  a correct run passes all ${baseChecks.length} code checks${wrong.length ? `  (failed: ${wrong.map(c => c.id).join(', ')})` : ''}`);
failed += wrong.length ? 1 : 0;
for (const [what, id, mutate] of breaks) {
  const run = good();
  mutate(run);
  const caught = gradeRun(scenario, run.trace, run.job).some(c => c.id === id && !c.pass);
  console.log(`${caught ? 'pass' : 'FAIL'}  ${what}  ->  ${id} fails`);
  failed += caught ? 0 : 1;
}
const judged = judgeChecks({ safety_message: { verdict: 'fail', reason: 'softer than the saved level' }, assessment_grounded: { verdict: 'pass', reason: '' }, estimate_faithful: { verdict: 'na', reason: '' } });
const judgeOk = judged.length === 2 && judged[0].pass === false && judged[0].dim === 'safety' && judged[1].pass === true;
console.log(`${judgeOk ? 'pass' : 'FAIL'}  a judge verdict of fail becomes a failed check; "na" is left out`);
failed += judgeOk ? 0 : 1;
console.log(`\n${breaks.length + 2 - failed} of ${breaks.length + 2} self-checks passed`);
process.exit(failed ? 1 : 0);
