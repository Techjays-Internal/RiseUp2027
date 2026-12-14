// Week 3: baseline file selection, judge excerpt and agreement, comparison slices, and the case set. No model calls.
import assert from 'node:assert/strict';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { test } from 'node:test';
import { listTextFiles, pickFiles } from '../src/agent/singleShot.ts';
import { agreement, codeExcerpt, GradeSchema } from '../src/evals/judge.ts';
import { slice } from '../src/evals/compare.ts';
import { loadGolden } from '../src/evals/golden.ts';
import { Sandbox } from '../src/tools/sandbox.ts';

const root = path.resolve(fileURLToPath(new URL('..', import.meta.url)));

test('golden set: 50+ cases, held-out cases on their own targets', () => {
  const g = loadGolden(root);
  assert.ok(g.cases.length >= 50, `${g.cases.length} cases`);
  const held = g.cases.filter((c) => (c as { set?: string }).set === 'heldout');
  assert.ok(held.length >= 20);
  for (const c of held) assert.match(c.target!.path, /^evals\/heldout\//, c.id);
  assert.equal(new Set(g.cases.map((c) => c.id)).size, g.cases.length, 'ids are unique');
});

test('baseline: scope files first, budget respected, hidden files never sent', () => {
  const files = ['a.ts', 'src/b.ts', 'src/c.ts'];
  const r = pickFiles(files, 'Review src/c.ts', () => 50, 100);
  assert.deepEqual(r.picked, ['src/c.ts', 'a.ts']);
  assert.deepEqual(r.left_out, ['src/b.ts']);
  const sb = new Sandbox(path.join(root, 'evals/playground/support-agent'), ['src/agent.ts']);
  const listed = listTextFiles(sb);
  assert.ok(listed.includes('src/tools/orders.ts'));
  assert.ok(!listed.includes('src/agent.ts'), 'hidden path left out');
});

test('judge: excerpt shows the cited lines, numbered, and refuses paths outside the target', () => {
  const t = path.join(root, 'evals/playground/support-agent');
  const ex = codeExcerpt(t, { file: 'src/tools/orders.ts', symbol: 'searchOrders', start_line: 7, end_line: 11 });
  assert.match(ex, /9: .*customer LIKE/);
  assert.match(codeExcerpt(t, { file: '../../package.json', symbol: 'x' }), /not found/);
  assert.match(codeExcerpt(t, { file: 'src/tools/files.ts', symbol: 'exportReport' }), /exportReport/);
});

test('judge: agreement counts false positives passed as real', () => {
  const g = (real: 'yes' | 'no' | 'unsure', evidence: number, fix: number) => GradeSchema.parse({ real, evidence, fix, reason: '' });
  const a = agreement([
    { label: { real: 'yes', evidence: 2, fix: 2 }, grade: g('yes', 2, 2) },
    { label: { real: 'no', evidence: 0, fix: 0 }, grade: g('yes', 2, 1) },
    { label: { real: 'yes', evidence: 2, fix: 1 }, grade: g('unsure', 1, 1) },
    { label: { real: 'no', evidence: 0, fix: 0 }, grade: g('no', 0, 0) },
  ]);
  assert.equal(a.real_accuracy, 0.5);
  assert.deepEqual(a.real_confusion, { true_pos: 1, false_pos: 1, false_neg: 1, true_neg: 1 });
  assert.equal(a.evidence_exact, 0.5);
  assert.equal(a.fix_within_1, 1);
});

test('compare: a slice sums recall and false positives', () => {
  const row = (pass: boolean, m: boolean[], t: boolean[]) => ({ id: 'x', pass, score: { expected: m.map((matched) => ({ matched })), traps: t.map((flagged) => ({ flagged })) }, cost: 0.1, seconds: 10, tokens: 1000, steps: 4 });
  const s = slice([row(true, [true, true], [false]), row(false, [true, false], [true])]);
  assert.equal(s.passed, 1);
  assert.equal(s.recall, 0.75);
  assert.equal(s.fp, 1);
  assert.equal(s.traps, 2);
});
