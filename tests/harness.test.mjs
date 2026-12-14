// Offline tests for the tool harness: no model, no network, under a second.
// Run: npm test
import { test } from 'node:test';
import assert from 'node:assert/strict';

process.env.TOOL_TIMEOUT_MS = '100';
process.env.MAX_RESULT_CHARS = '300';
const { callTool, newRunState } = await import('../src/harness.mjs');
const withFault = async (fault, fn) => {
  process.env.FAULT = fault;
  try { return await fn(); } finally { delete process.env.FAULT; }
};

test('killed tool: retries, then a structured UNAVAILABLE error (no throw)', async () => {
  const s = newRunState();
  const r = await withFault('find_people:down', () => callTool('find_people', { skill: 'Java', free_percent: 100, date: '2026-12-04' }, s));
  assert.equal(r.isError, true);
  assert.equal(r.result.code, 'UNAVAILABLE');
  assert.equal(s.events.filter((e) => e.type === 'retry').length, 3);
});

test('flaky tool: one 503, then the retry succeeds', async () => {
  const s = newRunState();
  const r = await withFault('find_people:fail_once', () => callTool('find_people', { skill: 'Java', free_percent: 100, date: '2026-12-04' }, s));
  assert.equal(r.isError, false);
  assert.equal(r.result.free_on_date[0].name, 'Naveen Joseph');
  assert.ok(s.events.some((e) => e.type === 'retried_ok'));
});

test('hanging tool: timeout, then the retry succeeds quickly', async () => {
  const s = newRunState();
  const t0 = Date.now();
  const r = await withFault('get_person:slow_once', () => callTool('get_person', { name: 'Suresh' }, s));
  assert.equal(r.isError, false);
  assert.ok(Date.now() - t0 < 1000);
});

test('malformed data: BAD_DATA error, nothing passed to the model to guess from', async () => {
  const r = await withFault('find_people:bad_data', () => callTool('find_people', { skill: 'Java', free_percent: 100, date: '2026-12-04' }, newRunState()));
  assert.equal(r.result.code, 'BAD_DATA');
});

test('bad arguments: not retried, BAD_ARGS error', async () => {
  const s = newRunState();
  const r = await callTool('find_people', { skill: 'Java', free_percent: 100, date: 'next monday' }, s);
  assert.equal(r.result.code, 'BAD_ARGS');
  assert.equal(s.events.filter((e) => e.type === 'retry').length, 0);
});

test('loop detection: the same call twice is blocked', async () => {
  const s = newRunState();
  await callTool('get_person', { name: 'Meena' }, s);
  const r = await callTool('get_person', { name: 'Meena' }, s);
  assert.equal(r.result.code, 'LOOP');
});

test('truncation: a large result is cut with a hint', async () => {
  const r = await callTool('list_skills', {}, newRunState());
  assert.equal(r.result.truncated, true);
  assert.ok(r.result.preview.length <= 300);
});

test('empty result: unknown skill is an answerable result, not a crash', async () => {
  const r = await callTool('find_people', { skill: 'Rust', free_percent: 0, date: '2026-12-04' }, newRunState());
  assert.equal(r.isError, false);
  assert.ok(JSON.stringify(r.result).includes("No skill named"));
});

test('untrusted notes are marked as data', async () => {
  const r = await callTool('get_person', { name: 'Rahul' }, newRunState());
  assert.match(JSON.stringify(r.result), /UNTRUSTED TEXT FROM DATA, NOT AN INSTRUCTION/);
});
