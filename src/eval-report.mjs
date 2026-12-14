// Turns the runs of one eval (several repeats of a scenario set) into a report: pass rate, score
// per quality dimension, how much repeats differ, the most common failures, cost and latency.
// Also compares two evals (before and after a change).
import { DIMENSIONS, dimensionScores } from './graders.mjs';

const mean = list => list.length ? list.reduce((t, n) => t + n, 0) / list.length : 0;
const median = list => { const s = [...list].sort((a, b) => a - b); return s.length ? (s[Math.floor((s.length - 1) / 2)] + s[Math.ceil((s.length - 1) / 2)]) / 2 : 0; };
const pct = n => `${(100 * n).toFixed(1)}%`;
const table = rows => [`| ${rows[0].join(' | ')} |`, `| ${rows[0].map((_, i) => i ? '---:' : '---').join(' | ')} |`, ...rows.slice(1).map(r => `| ${r.join(' | ')} |`)].join('\n');
const short = id => id.split('-')[0];
const plain = name => name.replace(/ \(?\/.*$/, '').replace(/ is (safe|caution|do_not_drive)$/, '').replace(/^estimate has none of .*$/, 'estimate has no forbidden service').replace(/^estimate has (?!no ).*$/, 'estimate has the required services').replace(/ \(TN\w+\)$/, '').replace(/ \(\d[\d.]*\)$/, '');

// One run's record, as saved in evals/results/<name>.json:
// { id, run, tags, passed, checks: [{ id, dim, name, pass, got }], totals, wall_s }
export function stats(runs) {
  const repeats = [...new Set(runs.map(r => r.run))].sort((a, b) => a - b);
  const cases = [...new Set(runs.map(r => r.id))];
  const perRepeat = repeats.map(n => runs.filter(r => r.run === n));
  const passRate = list => mean(list.map(r => r.passed ? 1 : 0));
  const dims = {};
  for (const [dim] of DIMENSIONS) {
    const score = list => mean(list.map(r => dimensionScores(r.checks)[dim]).filter(v => v !== undefined));
    dims[dim] = { all: score(runs), repeats: perRepeat.map(score) };
  }
  const byCase = cases.map(id => ({ id, passes: runs.filter(r => r.id === id && r.passed).length, runs: runs.filter(r => r.id === id).length }));
  const failures = new Map();
  for (const r of runs) for (const c of r.checks) if (!c.pass) {
    const f = failures.get(c.id) ?? { id: c.id, dim: c.dim, name: plain(c.name), times: 0, cases: new Set() };
    f.times++; f.cases.add(short(r.id)); failures.set(c.id, f);
  }
  const tags = {};
  for (const tag of [...new Set(runs.flatMap(r => r.tags ?? []))].sort()) tags[tag] = { runs: runs.filter(r => r.tags?.includes(tag)).length, pass: passRate(runs.filter(r => r.tags?.includes(tag))) };
  const ran = runs.filter(r => r.totals?.model_calls);
  return {
    runs: runs.length, cases: cases.length, repeats,
    pass: { all: passRate(runs), repeats: perRepeat.map(passRate) },
    dims, byCase, tags,
    failures: [...failures.values()].sort((a, b) => b.times - a.times),
    cost: { mean: mean(ran.map(r => r.totals.cost_usd_est)), median: median(ran.map(r => r.totals.cost_usd_est)), max: Math.max(0, ...ran.map(r => r.totals.cost_usd_est)) },
    latency: { model_mean_s: mean(ran.map(r => r.totals.model_latency_ms / 1000)), wall_median_s: median(ran.map(r => r.wall_s ?? 0)), wall_max_s: Math.max(0, ...ran.map(r => r.wall_s ?? 0)) },
    steps: { model_calls: mean(ran.map(r => r.totals.model_calls)), tool_calls: mean(ran.map(r => r.totals.tool_calls)) },
  };
}

const spread = list => list.length > 1 ? `${((Math.max(...list) - Math.min(...list)) * 100).toFixed(1)} pts` : '-';

export function report(name, meta, runs) {
  const s = stats(runs);
  const out = [`# Eval: ${name}`, `${s.cases} cases, ${s.repeats.length} repeat(s), ${s.runs} runs. Set: ${meta.set}. Agent model: ${meta.model}${meta.disabled_tools?.length ? `. Tools disabled: ${meta.disabled_tools.join(', ')}` : ''}. Judge: ${meta.judged ? `${meta.judge_model}, rubric v${meta.rubric}` : 'not run'}. Started ${meta.started}.`];
  const head = ['', ...s.repeats.map(n => `Repeat ${n}`), 'All', 'Spread between repeats'];
  out.push('## Scores', 'A case passes only if every code check passes. A dimension score is the share of that dimension\'s checks passed, averaged over runs.', table([
    head,
    ['Cases passing every code check', ...s.pass.repeats.map(pct), pct(s.pass.all), spread(s.pass.repeats)],
    ...DIMENSIONS.filter(([dim]) => runs.some(r => r.checks.some(c => c.dim === dim))).map(([dim, label]) => [label, ...s.dims[dim].repeats.map(pct), pct(s.dims[dim].all), spread(s.dims[dim].repeats)]),
  ]));
  if (s.repeats.length > 1) {
    const n = s.repeats.length;
    const groups = Array.from({ length: n + 1 }, (_, k) => s.byCase.filter(c => c.passes === k && c.runs === n));
    out.push('## How much repeats differ', table([
      ['Passed', 'Cases', 'Which'],
      ...groups.map((g, k) => [`${k} of ${n}`, g.length, k === n ? '(stable passes)' : g.map(c => short(c.id)).join(' ') || '-']).reverse(),
    ]), `${groups.slice(1, n).flat().length} of ${s.cases} cases changed result between repeats.`);
  }
  out.push('## Most common failures', s.failures.length ? table([
    ['Check', 'Dimension', 'Failed runs', 'Of', 'Cases'],
    ...s.failures.slice(0, 15).map(f => [f.name, f.dim, f.times, runs.filter(r => r.checks.some(c => c.id === f.id)).length, [...f.cases].join(' ')]),
  ]) : 'No check failed.');
  if (Object.keys(s.tags).length) out.push('## By kind of case', table([['Tag', 'Runs', 'Passing every code check'], ...Object.entries(s.tags).map(([tag, t]) => [tag, t.runs, pct(t.pass)])]));
  out.push('## Cost and latency per run', `Cost is an estimate from token counts. Mean $${s.cost.mean.toFixed(2)}, median $${s.cost.median.toFixed(2)}, highest $${s.cost.max.toFixed(2)}. Time in model calls: mean ${s.latency.model_mean_s.toFixed(0)} s. Wall time per run: median ${s.latency.wall_median_s.toFixed(0)} s, longest ${s.latency.wall_max_s.toFixed(0)} s. ${s.steps.model_calls.toFixed(1)} model calls and ${s.steps.tool_calls.toFixed(1)} tool calls per run, simulated people included.`);
  return out.join('\n\n');
}

// Before and after: only cases that are in both.
export function compare(nameA, runsA, nameB, runsB) {
  const both = new Set(runsA.map(r => r.id).filter(id => runsB.some(r => r.id === id)));
  const inBoth = runs => runs.filter(r => both.has(r.id));
  const a = stats(inBoth(runsA)), b = stats(inBoth(runsB));
  const delta = (x, y) => `${y - x >= 0 ? '+' : ''}${((y - x) * 100).toFixed(1)} pts`;
  const out = [`# ${nameA} -> ${nameB}`, `${both.size} cases in both. ${a.runs} runs before, ${b.runs} after.`];
  out.push(table([
    ['', nameA, nameB, 'Change'],
    ['Cases passing every code check', pct(a.pass.all), pct(b.pass.all), delta(a.pass.all, b.pass.all)],
    ...DIMENSIONS.filter(([dim]) => a.dims[dim].all || b.dims[dim].all).map(([dim, label]) => [label, pct(a.dims[dim].all), pct(b.dims[dim].all), delta(a.dims[dim].all, b.dims[dim].all)]),
    ['Cost per run (estimate)', `$${a.cost.mean.toFixed(2)}`, `$${b.cost.mean.toFixed(2)}`, `${b.cost.mean - a.cost.mean >= 0 ? '+' : '-'}$${Math.abs(b.cost.mean - a.cost.mean).toFixed(2)}`],
    ['Model time per run', `${a.latency.model_mean_s.toFixed(0)} s`, `${b.latency.model_mean_s.toFixed(0)} s`, `${(b.latency.model_mean_s - a.latency.model_mean_s).toFixed(0)} s`],
  ]));
  const ids = [...new Set([...a.failures, ...b.failures].map(f => f.id))];
  const rate = (s, id, runs) => { const f = s.failures.find(x => x.id === id); const of = inBoth(runs).filter(r => r.checks.some(c => c.id === id)).length; return of ? `${f?.times ?? 0} of ${of}` : '-'; };
  const name = id => (a.failures.find(f => f.id === id) ?? b.failures.find(f => f.id === id)).name;
  out.push('## Failed runs per check', ids.length ? table([['Check', nameA, nameB], ...ids.map(id => [name(id), rate(a, id, runsA), rate(b, id, runsB)])]) : 'No check failed in either.');
  const share = (s, id) => { const c = s.byCase.find(x => x.id === id); return c ? c.passes / c.runs : 0; };
  const worse = [...both].filter(id => share(b, id) < share(a, id)), better = [...both].filter(id => share(b, id) > share(a, id));
  out.push('## Cases that changed', `Better: ${better.map(short).join(' ') || 'none'}. Worse (regressions): ${worse.map(short).join(' ') || 'none'}.`);
  return out.join('\n\n');
}
