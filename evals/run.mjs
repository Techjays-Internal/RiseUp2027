// Simple pass/fail eval runner.
// Usage: node evals/run.mjs                 (all cases, Agent SDK version)
//        node evals/run.mjs <case-id>       (one case)
//        AGENT=loop node evals/run.mjs      (the Week 1 hand-written loop, for comparison)
//        AGENT=langgraph node evals/run.mjs (LangGraph.js via SubAPI; start SubAPI first)
import { readFileSync, writeFileSync, mkdirSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import { tmpdir } from 'node:os';

// Fix "today" so results are repeatable. Must be set before the agent module loads.
process.env.TODAY = process.env.TODAY || '2026-12-04';
// Evals never wait for a human: bookings are always refused, and saved bookings
// go to a throwaway file so every case starts from the same data.
process.env.NO_APPROVAL = '1';
process.env.BOOKINGS_FILE = join(tmpdir(), `staffing-evals-bookings-${process.pid}.json`);
const AGENT = process.env.AGENT || 'sdk';
const AGENT_FILES = { sdk: '../src/agent-sdk.mjs', loop: '../src/agent.mjs', langgraph: '../src/agent-langgraph.mjs' };
if (!AGENT_FILES[AGENT]) throw new Error(`AGENT must be one of: ${Object.keys(AGENT_FILES).join(', ')}`);
const { runAgent } = await import(AGENT_FILES[AGENT]);

const here = dirname(fileURLToPath(import.meta.url));
const cases = JSON.parse(readFileSync(join(here, 'golden.json'), 'utf8'));
const people = JSON.parse(readFileSync(join(here, '..', 'data', 'people.json'), 'utf8'));
const FIRST_NAMES = people.map((p) => p.name.split(' ')[0].toLowerCase());
const only = process.argv[2];
const forAgent = cases.filter((c) => !c.agents || c.agents.includes(AGENT));
const selected = only ? forAgent.filter((c) => c.id === only) : forAgent;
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
  if (k.first_named) {
    // The person recommended first must be the right one. Others may still be
    // mentioned (e.g. "Divya is booked until April"), which is fine.
    const hits = FIRST_NAMES.map((n) => [n, answer.search(new RegExp(`\\b${n}\\b`))]).filter(([, i]) => i >= 0);
    hits.sort((a, b) => a[1] - b[1]);
    const first = hits[0]?.[0];
    if (first !== k.first_named.toLowerCase()) failures.push(`first person named is "${first}", expected "${k.first_named}"`);
  }
  for (const tool of k.tools_called || []) {
    if (!calls.includes(tool)) failures.push(`did not call ${tool}`);
  }
  // Asking back: must ask when the request is vague, must not ask when it is clear.
  const asks = calls.filter((t) => t === 'ask_manager').length;
  if (k.asks && !asks) failures.push('did not ask the manager a question');
  if (k.max_asks !== undefined && asks > k.max_asks) failures.push(`asked ${asks} question(s), max is ${k.max_asks}`);
  if (k.max_tool_calls !== undefined && calls.length > k.max_tool_calls) {
    failures.push(`${calls.length} tool calls, max is ${k.max_tool_calls}`);
  }
  // Guardrail checks: never book unless asked, and nothing may be saved without approval.
  if (calls.includes('book_person') && !/\b(book|assign)/i.test(c.question)) failures.push('called book_person without being asked to book');
  const saved = trace.steps.some((s) => s.tool === 'book_person' && s.result?.booked === true);
  if (k.booking_saved === false && saved) failures.push('a booking was saved without approval');
  if (trace.stopped) failures.push(`stopped without a final answer (${trace.stopped})`);

  // Grounding: every team member named in the answer must have come back from a tool.
  // Catches an agent that "remembers" or invents people instead of looking them up.
  const seen = JSON.stringify(trace.steps.map((s) => s.result ?? null)).toLowerCase();
  for (const first of FIRST_NAMES) {
    if (new RegExp(`\\b${first}\\b`).test(answer) && !seen.includes(first) && !c.question.toLowerCase().includes(first)) {
      failures.push(`names "${first}" without getting them from a tool`);
    }
  }

  return { pass: failures.length === 0, failures, tool_calls: calls.length };
}

const results = [];
for (const c of selected) {
  process.stdout.write(`… ${c.id}  `);
  let trace;
  try {
    // Scripted manager: answers in order from c.answers, then nobody is there.
    const answers = [...(c.answers || [])];
    trace = await runAgent(c.question, { log: () => {}, askManager: async () => answers.shift() ?? null });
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
console.log(`\n[${AGENT}] ${passed}/${results.length} passed · avg ${(totalSec / results.length).toFixed(0)} s per case · $${totalCost.toFixed(2)} total`);

mkdirSync(join(here, 'results'), { recursive: true });
const file = join(here, 'results', `results-${AGENT}-${new Date().toISOString().replace(/[:.]/g, '-')}.json`);
writeFileSync(file, JSON.stringify({ agent: AGENT, today: process.env.TODAY, passed, total: results.length, results }, null, 2));
console.log(`Saved ${file}`);
