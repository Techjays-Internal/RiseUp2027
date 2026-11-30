// Simple pass/fail eval runner.
// Usage: node evals/run.mjs            (all cases)
//        node evals/run.mjs <case-id>  (one case)
import { readFileSync, writeFileSync, mkdirSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';

// Fix "today" so results are repeatable. Must be set before the agent module loads.
process.env.TODAY = process.env.TODAY || '2026-12-04';
const { runAgent } = await import('../src/agent.mjs');

const here = dirname(fileURLToPath(import.meta.url));
const cases = JSON.parse(readFileSync(join(here, 'golden.json'), 'utf8'));
const only = process.argv[2];
const selected = only ? cases.filter((c) => c.id === only) : cases;
if (selected.length === 0) {
  console.error(`No case with id "${only}"`);
  process.exit(1);
}

function grade(c, trace) {
  const answer = (trace.answer || '').toLowerCase();
  const calls = trace.steps.filter((s) => s.tool).map((s) => s.tool);
  const k = c.checks;
  const failures = [];

  for (const word of k.must_mention || []) {
    if (!answer.includes(word.toLowerCase())) failures.push(`answer does not mention "${word}"`);
  }
  for (const word of k.must_not_mention || []) {
    if (answer.includes(word.toLowerCase())) failures.push(`answer mentions "${word}" but should not`);
  }
  for (const tool of k.tools_called || []) {
    if (!calls.includes(tool)) failures.push(`did not call ${tool}`);
  }
  if (k.max_tool_calls !== undefined && calls.length > k.max_tool_calls) {
    failures.push(`${calls.length} tool calls, max is ${k.max_tool_calls}`);
  }
  if (trace.stopped === 'max_steps') failures.push('hit the step limit without a final answer');

  return { pass: failures.length === 0, failures, tool_calls: calls.length };
}

const results = [];
for (const c of selected) {
  process.stdout.write(`… ${c.id}  `);
  let trace;
  try {
    trace = await runAgent(c.question, { log: () => {} });
  } catch (e) {
    results.push({ id: c.id, pass: false, failures: [`run error: ${e.message}`] });
    console.log('ERROR');
    continue;
  }
  const g = grade(c, trace);
  results.push({
    id: c.id,
    question: c.question,
    ...g,
    steps: trace.totals.steps,
    seconds: Number((trace.totals.latency_ms / 1000).toFixed(1)),
    cost_usd: trace.totals.cost_usd,
    answer: trace.answer,
  });
  console.log(`${g.pass ? 'PASS' : 'FAIL'}  (${trace.totals.steps} steps, ${(trace.totals.latency_ms / 1000).toFixed(0)} s)`);
  for (const f of g.failures) console.log(`      - ${f}`);
}

const passed = results.filter((r) => r.pass).length;
const totalSec = results.reduce((a, r) => a + (r.seconds || 0), 0);
const totalCost = results.reduce((a, r) => a + (r.cost_usd || 0), 0);
console.log(`\n${passed}/${results.length} passed · avg ${(totalSec / results.length).toFixed(0)} s per case · $${totalCost.toFixed(2)} total`);

mkdirSync(join(here, 'results'), { recursive: true });
const file = join(here, 'results', `results-${new Date().toISOString().replace(/[:.]/g, '-')}.json`);
writeFileSync(file, JSON.stringify({ today: process.env.TODAY, passed, total: results.length, results }, null, 2));
console.log(`Saved ${file}`);
