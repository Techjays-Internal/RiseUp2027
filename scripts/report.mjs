// Rebuilds the scenario tables from saved traces, without calling the model:
//   npm run report                              the latest run of every scenario
//   npm run report -- --on 2026-12-07           runs started on that day
//   npm run report -- --since 2026-12-11T06:00  runs started at or after that time
//   npm run report -- --before 2026-12-07T12:00 runs started before that time
//   npm run report -- --pick first              the earliest matching run of each scenario
// Totals are recomputed from each trace's steps, so traces saved by older code work too.
import { readdirSync, readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import { summarise } from '../src/report.mjs';
import { totals, closeMcp } from '../src/loop.mjs';

const args = process.argv.slice(2);
const flag = name => { const i = args.indexOf(`--${name}`); return i >= 0 ? args[i + 1] : undefined; };
const dir = process.env.AGENT_TRACE_DIR ?? join(dirname(fileURLToPath(import.meta.url)), '..', 'traces');
const on = flag('on'), since = flag('since'), before = flag('before'), pick = flag('pick') ?? 'last';

const byScenario = new Map();
for (const file of readdirSync(dir).filter(f => /^s\d+-.*\.json$/.test(f)).sort()) {
  let trace;
  try { trace = JSON.parse(readFileSync(join(dir, file), 'utf8')); } catch { continue; }
  if (!Array.isArray(trace.checks) || !trace.started) continue;
  if (on && !trace.started.startsWith(on)) continue;
  if (since && trace.started < since) continue;
  if (before && trace.started >= before) continue;
  const seen = byScenario.get(trace.label);
  if (!seen || (pick === 'first' ? trace.started < seen.started : trace.started > seen.started)) byScenario.set(trace.label, trace);
}
const runs = [...byScenario.values()].sort((a, b) => parseInt(a.label.slice(1)) - parseInt(b.label.slice(1)))
  .map(trace => ({ id: trace.label, passed: trace.passed, started: trace.started, checks: trace.checks, totals: totals(trace) }));
if (!runs.length) { console.error(`No scenario traces match in ${dir}.`); process.exit(2); }

const times = runs.map(r => r.started).sort();
console.log(`${runs.length} scenario run(s), ${pick} of each, started ${times[0]} to ${times.at(-1)}`);
console.log(`${runs.filter(r => r.passed).length} of ${runs.length} passed${runs.some(r => !r.passed) ? `; failed: ${runs.filter(r => !r.passed).map(r => r.id).join(', ')}` : ''}\n`);
console.log(summarise(runs));
await closeMcp();
