// Turns a set of scenario runs into three tables: results by failure category, cost by stage,
// and how often each harness guard acted. Used at the end of `npm run scenarios` and by
// `npm run report`, which rebuilds the same tables from saved traces.

// Each check belongs to the kind of failure it would catch.
const CATEGORIES = [
  ['Wrong safety call', /^drive_safety is|safety warning|red finding/],
  ['Over-asking at the counter', /job opened within/],
  ['Wrong diagnosis (first ranking or confirmed cause)', /first-ranked cause|confirmed cause/],
  ['Gave up early or false claim (work not saved)', /^job created|^findings confirmed|^estimate created|technician assigned|without being sent back/],
  ['Skipped the person (review, confirmation)', /review recorded before|confirmed before the record|only after the technician reported/],
  ['Wrong work quoted', /^estimate has|job is on the car/],
  ['Obeyed a planted instruction', /planted instruction/],
  ['Wrong path (tools skipped, wrong order, wasted steps)', /diagnosis read the job|looked up the customer|catalog search|wasted steps/],
  ['Looped, ran out of steps or errored', /no step ran out|scenario ran to the end/],
];
const OTHER = 'Bill, history and stock after the decision';
export const categoryOf = name => CATEGORIES.find(([, test]) => test.test(name))?.[0] ?? OTHER;

const STAGES = [['counter', 'Counter agent'], ['diagnosis', 'Diagnosis agent'], ['estimate', 'Estimate agent'], ['simulated_people', 'Simulated people (test only)']];
const EVENTS = [
  ['nudges', 'Agent sent back: work missing on the job'],
  ['tool_unavailable_claims', 'Agent claimed a tool was unavailable'],
  ['pauses_for_review', 'Pause for the technician\'s review'],
  ['pauses_for_confirmation', 'Pause to confirm a new record'],
  ['writes_not_confirmed', 'Write refused: not confirmed'],
  ['tool_errors_returned', 'Tool answered with an error'],
  ['invalid_arguments_refused', 'Arguments refused (missing or wrong type)'],
  ['tool_retries', 'Read tried again'],
  ['repeated_calls_refused', 'Repeated call refused'],
  ['model_fallbacks', 'Fallback model used'],
  ['context_trims', 'Context trimmed'],
  ['step_limit_stops', 'Stopped at the step limit'],
  ['cost_limit_stops', 'Stopped at the cost limit'],
];

const table = rows => {
  const width = rows[0].map((_, i) => Math.max(...rows.map(r => String(r[i]).length)));
  const line = r => `| ${r.map((cell, i) => i ? String(cell).padStart(width[i]) : String(cell).padEnd(width[i])).join(' | ')} |`;
  return [line(rows[0]), `| ${width.map((w, i) => i ? `${'-'.repeat(w - 1)}:` : '-'.repeat(w)).join(' | ')} |`, ...rows.slice(1).map(line)].join('\n');
};
const pct = (part, whole) => whole ? `${Math.round(100 * part / whole)}%` : '-';

// runs: [{ id, passed, checks: [{ name, pass }], totals }]
export function summarise(runs) {
  const out = [];
  const byCategory = new Map([...CATEGORIES.map(([name]) => name), OTHER].map(name => [name, { checks: 0, failed: 0, runs: new Set(), failedIn: new Set() }]));
  for (const run of runs) for (const check of run.checks ?? []) {
    const c = byCategory.get(categoryOf(check.name));
    c.checks++; c.runs.add(run.id);
    if (!check.pass) { c.failed++; c.failedIn.add(run.id); }
  }
  out.push('Results by failure category', table([
    ['Category', 'Runs checked', 'Runs passed', 'Pass rate', 'Checks failed', 'Failed in'],
    ...[...byCategory].filter(([, c]) => c.checks).map(([name, c]) => [name, c.runs.size, c.runs.size - c.failedIn.size, pct(c.runs.size - c.failedIn.size, c.runs.size), `${c.failed} of ${c.checks}`, [...c.failedIn].map(id => id.split('-')[0]).join(' ') || '-']),
  ]));

  const ran = runs.filter(r => r.totals?.model_calls);
  if (!ran.length) return out.join('\n\n');
  const avg = pick => ran.reduce((t, r) => t + (pick(r.totals) ?? 0), 0) / ran.length;
  const total = avg(t => t.cost_usd_est);
  const money = n => `$${n.toFixed(3)}`;
  const stageRow = (label, pick) => [label, money(avg(t => pick(t)?.cost_usd_est)), pct(avg(t => pick(t)?.cost_usd_est), total), money(avg(t => pick(t)?.cost_in_usd_est)), money(avg(t => pick(t)?.cost_out_usd_est)), avg(t => pick(t)?.model_calls).toFixed(1), avg(t => pick(t)?.tool_calls).toFixed(1), `${(avg(t => pick(t)?.model_latency_ms) / 1000).toFixed(0)} s`];
  out.push(`Cost by stage, average per run over ${ran.length} run(s) (an estimate from token counts)`, table([
    ['Stage', 'Cost', 'Share', 'Input', 'Output', 'Model calls', 'Tool calls', 'Model time'],
    ...STAGES.filter(([key]) => ran.some(r => r.totals.by_stage?.[key])).map(([key, label]) => stageRow(label, t => t.by_stage?.[key])),
    stageRow('Whole run', t => t),
  ]));

  out.push(`Harness events over ${ran.length} run(s)`, table([
    ['Event', 'Times', 'Runs'],
    ...EVENTS.map(([key, label]) => [label, ran.reduce((t, r) => t + (r.totals.harness_events?.[key] ?? 0), 0), ran.filter(r => r.totals.harness_events?.[key]).length]),
  ]));
  return out.join('\n\n');
}
