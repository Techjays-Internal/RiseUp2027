// `compare` (Week 3): one table across eval runs — engines, models, repeats — so baseline, model swap and run-to-run
// variance are read side by side. Also splits every run into the dev set (cases the prompt was tuned on) and the
// held-out set (written after tuning, never used to change the prompt).
import { existsSync, readFileSync, writeFileSync } from 'node:fs';
import path from 'node:path';
import { loadGolden } from './golden.ts';

interface Row { id: string; pass: boolean; score: { expected: { matched: boolean }[]; traps: { flagged: boolean }[] }; cost: number; seconds: number; tokens: number; steps: number }
interface Summary { engine: string; model: string; max_steps: number; cases: number; rows: Row[]; finished_at: string }

export function slice(rows: Row[]) {
  const exp = rows.flatMap((r) => r.score.expected);
  const traps = rows.flatMap((r) => r.score.traps);
  const n = rows.length || 1;
  return {
    cases: rows.length,
    passed: rows.filter((r) => r.pass).length,
    recall: exp.length ? exp.filter((x) => x.matched).length / exp.length : null,
    found: exp.filter((x) => x.matched).length,
    expected: exp.length,
    fp: traps.filter((t) => t.flagged).length,
    traps: traps.length,
    cost: rows.reduce((a, r) => a + r.cost, 0),
    avg_seconds: rows.reduce((a, r) => a + r.seconds, 0) / n,
    avg_tokens: rows.reduce((a, r) => a + r.tokens, 0) / n,
    avg_steps: rows.reduce((a, r) => a + r.steps, 0) / n,
  };
}

const stdev = (xs: number[]) => {
  if (xs.length < 2) return 0;
  const m = xs.reduce((a, b) => a + b, 0) / xs.length;
  return Math.sqrt(xs.reduce((a, b) => a + (b - m) ** 2, 0) / (xs.length - 1));
};

export function compare(root: string, dirs: string[], outFile: string) {
  const golden = loadGolden(root);
  const setOf = new Map(golden.cases.map((c) => [c.id, (c as { set?: string }).set ?? 'dev']));
  const runs = dirs.map((d) => {
    const f = path.join(path.resolve(d), 'summary.json');
    if (!existsSync(f)) throw new Error(`no summary.json in ${d}`);
    const s = JSON.parse(readFileSync(f, 'utf8')) as Summary;
    const judgeFile = path.join(path.resolve(d), 'judge.json');
    const judge = existsSync(judgeFile) ? (JSON.parse(readFileSync(judgeFile, 'utf8')) as { est_precision: number | null }) : undefined;
    return { dir: path.basename(path.resolve(d)), s, judge, all: slice(s.rows), dev: slice(s.rows.filter((r) => setOf.get(r.id) !== 'heldout')), held: slice(s.rows.filter((r) => setOf.get(r.id) === 'heldout')) };
  });
  const pct = (x: number | null) => (x === null ? '-' : `${Math.round(x * 100)}%`);
  const cell = (x: ReturnType<typeof slice>) => (x.cases ? `${x.passed}/${x.cases} · ${x.found}/${x.expected} (${pct(x.recall)}) · FP ${x.fp}/${x.traps}` : '-');

  // Repeats: runs with the same engine + model + max steps.
  const groups = new Map<string, typeof runs>();
  for (const r of runs) {
    const k = `${r.s.engine} · ${r.s.model} · ${r.s.max_steps} steps`;
    groups.set(k, [...(groups.get(k) ?? []), r]);
  }
  const variance = [...groups.entries()].filter(([, rs]) => rs.length > 1).map(([k, rs]) => {
    const rec = rs.map((r) => r.all.recall ?? 0);
    const pass = rs.map((r) => r.all.passed / (r.all.cases || 1));
    const ids = [...new Set(rs.flatMap((r) => r.s.rows.map((x) => x.id)))];
    const flaky = ids.filter((id) => new Set(rs.map((r) => r.s.rows.find((x) => x.id === id)?.pass)).size > 1);
    return `| ${k} | ${rs.length} | ${pct(Math.min(...pass))}–${pct(Math.max(...pass))} | ${pct(Math.min(...rec))}–${pct(Math.max(...rec))} (sd ${(stdev(rec) * 100).toFixed(1)} pts) | ${flaky.length ? flaky.join(', ') : 'none'} |`;
  });

  const md = [
    '# Eval comparison',
    '',
    `Generated ${new Date().toISOString()} from ${runs.length} run(s). Each cell: cases passed · expected issues found (recall) · false positives on safe-code traps. **Dev** = cases the prompt was tuned on (AA-001–028); **held-out** = cases written after tuning (AA-029–051), never used to change the prompt.`,
    '',
    '| Run | Engine | Model | Max steps | All cases | Dev | Held-out | Judge precision | Est. $ | Avg s / case | Avg steps |',
    '|---|---|---|---|---|---|---|---|---|---|---|',
    ...runs.map((r) => `| ${r.dir} | ${r.s.engine} | ${r.s.model} | ${r.s.max_steps} | ${cell(r.all)} | ${cell(r.dev)} | ${cell(r.held)} | ${r.judge ? pct(r.judge.est_precision) : '-'} | ${r.all.cost.toFixed(2)} | ${r.all.avg_seconds.toFixed(0)} | ${r.all.avg_steps.toFixed(1)} |`),
    '',
    ...(variance.length ? ['## Repeated runs', '', '| Config | Runs | Pass rate range | Recall range | Cases that flipped |', '|---|---|---|---|---|', ...variance, ''] : []),
    '## Per case',
    '',
    `| Case | Set | ${runs.map((r, i) => `${i + 1}. ${r.s.engine}/${r.s.model}`).join(' | ')} |`,
    `|---|---|${runs.map(() => '---').join('|')}|`,
    ...[...new Set(runs.flatMap((r) => r.s.rows.map((x) => x.id)))].sort().map((id) => `| ${id} | ${setOf.get(id) ?? '?'} | ${runs.map((r) => {
      const row = r.s.rows.find((x) => x.id === id);
      return row ? (row.pass ? 'PASS' : 'fail') : '';
    }).join(' | ')} |`),
    '',
  ].join('\n');
  writeFileSync(outFile, md);
  for (const r of runs) console.log(`${r.dir.padEnd(44)} ${r.s.engine.padEnd(6)} ${r.s.model.padEnd(14)} all ${cell(r.all)} | dev ${cell(r.dev)} | held-out ${cell(r.held)} | $${r.all.cost.toFixed(2)}`);
  if (variance.length) console.log(`\nrepeats:\n${variance.join('\n')}`);
  console.log(`\nsaved: ${outFile}`);
}
