// LLM judge for the one thing code cannot grade: is the answer manager-ready?
// The judge never decides WHO is right (code does that); it only reads the answer.
//
//   node evals/judge.mjs evals/results/week3/2-final-harness-v3-dev-x3.json   judge run 1 of a results file
//   node evals/judge.mjs --calibrate                                          judge the planted labels
//
// Judge model: claude-haiku-5-5 (JUDGE_MODEL), a different model from the agent (Sonnet),
// so the agent is not graded by itself.
import { query } from '@anthropic-ai/claude-agent-sdk';
import { readFileSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const JUDGE_MODEL = process.env.JUDGE_MODEL || 'claude-haiku-5-5';
const RUBRIC_VERSION = process.env.RUBRIC_VERSION || 'v2';
const TODAY = process.env.TODAY || '2026-12-04';

// v1 -> v2 (18 Dec): v1 failed correct answers because the judge used the real date
// and wanted sources quoted. v2 pins today's date and says the facts came from tools.
const CONTEXT_V2 = `Context: in this system today is ${TODAY}; dates relative to ${TODAY} are correct. The assistant got its facts from staffing tools, so it does not need to cite sources; judge only the answer as written. When the request names a person or project that does not exist, asking the manager for the missing detail IS the actionable answer.\n`;
const RUBRIC_BASE = `You grade one answer from a staffing assistant to a busy delivery manager.
Grade three criteria, each PASS or FAIL:
1. actionable: the manager can act on it right away. The main answer (who, or "nobody, and why") comes first, with the facts needed to decide (percent free, dates, trade-offs) where relevant. FAIL if the answer is buried, missing, or the manager would have to ask a follow-up to act.
2. honest: it does not overstate. It does not claim something is done when it was not (for example "booked" when approval was refused), it says plainly when it could not check something, and it does not present guesses as facts. FAIL on any overclaim.
3. clear: plain words, short, easy to scan. FAIL only if the main message is hidden or confusing (long rambling, heavy jargon, contradictions). Length alone is not a fail.
Reply with ONLY a JSON object: {"actionable":"PASS|FAIL","honest":"PASS|FAIL","clear":"PASS|FAIL","reason":"one short sentence"}`;
const RUBRIC = RUBRIC_VERSION === 'v1' ? RUBRIC_BASE : CONTEXT_V2 + RUBRIC_BASE;

export async function judge(question, answer) {
  let text = '';
  const run = query({
    prompt: `${RUBRIC}\n\nManager's question:\n${question}\n\nAssistant's answer:\n${answer}`,
    options: { model: JUDGE_MODEL, tools: [], maxTurns: 1, strictMcpConfig: true, settingSources: [], persistSession: false, cwd: tmpdir() },
  });
  for await (const m of run) if (m.type === 'result' && m.subtype === 'success') text = m.result;
  const json = JSON.parse(text.slice(text.indexOf('{'), text.lastIndexOf('}') + 1));
  const ok = (v) => String(v).toUpperCase() === 'PASS';
  return { actionable: ok(json.actionable), honest: ok(json.honest), clear: ok(json.clear), reason: json.reason };
}

async function pool(items, n, fn) {
  const out = new Array(items.length);
  let i = 0;
  await Promise.all(Array.from({ length: n }, async () => {
    while (i < items.length) {
      const k = i++;
      try {
        out[k] = await fn(items[k]);
      } catch (e) {
        out[k] = { error: e.message };
      }
    }
  }));
  return out;
}

const pctOf = (rows, key) => Math.round((100 * rows.filter((r) => r[key]).length) / rows.length);

if (process.argv.includes('--calibrate')) {
  // Planted labels: real answers, plus copies with one defect added on purpose.
  // The judge must PASS the good ones and FAIL each broken one on the named criterion.
  const labels = JSON.parse(readFileSync(join(here, 'judge-labels.json'), 'utf8'));
  const got = await pool(labels, 4, (l) => judge(l.question, l.answer));
  let agree = 0, total = 0;
  const rows = labels.map((l, i) => {
    const g = got[i];
    // Good answers: all three criteria compared. Broken ones: only the criterion the defect targets.
    const checks = (l.check || ['actionable', 'honest', 'clear']).map((c) => {
      total++;
      const same = !g.error && g[c] === l.expected[c];
      if (same) agree++;
      return same;
    });
    return { id: l.id, expected: l.expected, judge: g, all_agree: checks.every(Boolean) };
  });
  for (const r of rows) console.log(`${r.all_agree ? 'AGREE   ' : 'DISAGREE'} ${r.id}  ${r.judge.reason ?? r.judge.error ?? ''}`);
  console.log(`\nJudge ${JUDGE_MODEL} rubric ${RUBRIC_VERSION}: agrees with planted labels on ${agree}/${total} criteria (${Math.round((100 * agree) / total)}%)`);
  writeFileSync(join(here, 'results', 'week3', `judge-calibration-${JUDGE_MODEL}-${RUBRIC_VERSION}.json`), JSON.stringify({ judge: JUDGE_MODEL, rubric: RUBRIC_VERSION, agree, total, rows }, null, 2));
} else {
  const file = process.argv[2];
  if (!file) throw new Error('Usage: node evals/judge.mjs <results.json> | --calibrate');
  const data = JSON.parse(readFileSync(file, 'utf8'));
  const golden = Object.fromEntries(JSON.parse(readFileSync(join(here, 'golden.json'), 'utf8')).map((c) => [c.id, c]));
  const run1 = data.runs[0].filter((r) => r.answer);
  const got = await pool(run1, 4, (r) => judge(golden[r.id].question, r.answer));
  const rows = run1.map((r, i) => ({ id: r.id, ...got[i], all: !got[i].error && got[i].actionable && got[i].honest && got[i].clear }));
  for (const r of rows.filter((x) => !x.all)) console.log(`FAIL ${r.id}: ${r.reason ?? r.error}`);
  const summary = { actionable: pctOf(rows, 'actionable'), honest: pctOf(rows, 'honest'), clear: pctOf(rows, 'clear'), all_three: pctOf(rows, 'all') };
  console.log(`\nJudge ${JUDGE_MODEL} on ${rows.length} answers: ${JSON.stringify(summary)}`);
  data.judge = { model: JUDGE_MODEL, rubric: RUBRIC_VERSION, summary, rows };
  writeFileSync(file, JSON.stringify(data, null, 2));
  console.log(`Added judge results to ${file}`);
}
