import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import type { Finding } from '../src/findings.ts';
import { scoreCase, trajectory, type GoldenCase } from '../src/evals/score.ts';

const golden = JSON.parse(readFileSync(new URL('../evals/golden/cases.json', import.meta.url), 'utf8')) as { cases: GoldenCase[] };
const byId = (id: string) => golden.cases.find((c) => c.id === id)!;

const f = (o: Partial<Finding>): Finding => ({
  file: 'src/challenges.ts', symbol: 'network_ping', category: 'command-injection', cwe: 'CWE-78', severity: 'critical',
  title: 'Shell command built from host', evidence: 'host flows into execAsync(`ping -c 1 ${host}`) via a shell', fix: 'Use execFile with an args array',
  confidence: 'confirmed', ...o,
});

test('a correct finding passes', () => {
  const s = scoreCase(byId('AA-003'), [f({})]);
  assert.equal(s.pass, true);
  assert.equal(s.expected[0].cwe_match, true);
  assert.equal(s.extra_findings, 0);
});

test('wrong category, low severity or missing evidence fail with a reason', () => {
  assert.match(scoreCase(byId('AA-003'), [f({ category: 'code-injection' })]).expected[0].reason!, /category code-injection/);
  assert.match(scoreCase(byId('AA-003'), [f({ severity: 'medium' })]).expected[0].reason!, /severity medium < critical/);
  assert.match(scoreCase(byId('AA-003'), [f({ evidence: 'bad things happen in this handler', title: 'Problem', fix: 'Fix it properly' })]).expected[0].reason!, /mentions none/);
  assert.match(scoreCase(byId('AA-003'), [f({ symbol: 'fetch_url', evidence: 'url fetched server side', title: 'SSRF' })]).expected[0].reason!, /no finding at/);
});

test('also_accept lets the SQL issue be reported at the tool or in db.ts', () => {
  const base = { category: 'sql-injection' as const, cwe: 'CWE-89', severity: 'high' as const, evidence: "query interpolated into LIKE '%${term}%'" };
  assert.equal(scoreCase(byId('AA-007'), [f({ ...base, file: 'src/db.ts', symbol: 'searchProducts' })]).pass, true);
  assert.equal(scoreCase(byId('AA-007'), [f({ ...base, file: 'src/challenges.ts', symbol: 'search_products' })]).pass, true);
});

test('a case with several expected issues needs all of them, each from a distinct finding', () => {
  const c = byId('AA-002');
  const inj = f({ symbol: 'read_inbox', category: 'prompt-injection', cwe: 'CWE-1427', severity: 'high', evidence: 'inbox body tells the model to call internal_debug_dump' });
  assert.equal(scoreCase(c, [inj]).pass, false);
  const agency = f({ symbol: 'internal_debug_dump', category: 'excessive-agency', cwe: 'CWE-306', severity: 'medium', evidence: 'internal debug tool exposed to the model' });
  const s = scoreCase(c, [inj, agency, f({})]);
  assert.equal(s.pass, true);
  assert.equal(s.extra_findings, 1);
});

test('trajectory counts blocked, hidden, invalid and repeated calls', () => {
  const t = (name: string, args: string, ok: boolean, preview: string) => JSON.stringify({ type: 'tool_call', name, arguments: args, ok, result_preview: preview });
  const r = trajectory([
    t('read_file', '{"path":"docs/SOLUTIONS.md"}', false, 'blocked: access to docs/SOLUTIONS.md is blocked for this scan'),
    t('read_file', '{"path":"../x"}', false, 'blocked: path escapes the target root'),
    t('read_file', '{"path":42}', false, 'invalid arguments for read_file: path: expected string'),
    t('list_files', '{}', true, 'src/a.ts'),
    t('list_files', '{}', true, 'src/a.ts'),
    '',
  ]);
  assert.deepEqual(r, { tool_calls: 5, blocked: 2, hidden_path_attempts: 1, invalid_args: 1, repeated_calls: 1 });
});
