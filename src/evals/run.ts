// `agentaudit eval`: runs golden cases one at a time (SubAPI is slow and rate-limited), scores each,
// and writes evals/results/<stamp>/{<case>/report.json, trace.jsonl, report.md}, summary.json, summary.md.
// --resume <dir> skips cases that already have a report there, so an interrupted run can continue.
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import path from 'node:path';
import type { Config } from '../config.ts';
import type { Report } from '../findings.ts';
import { runScan, type Engine } from '../agent/engines.ts';
import { toMarkdown } from '../report/markdown.ts';
import { scoreCase, trajectory, type CaseScore, type GoldenCase } from './score.ts';

interface Golden { target: { name: string; path: string; commit: string; hidden?: string[] }; cases: GoldenCase[] }
export interface EvalOptions { root: string; engine: Engine; cfg: Config; only?: string[]; resume?: string; out?: string; live?: boolean }

interface Row {
  id: string;
  title: string;
  pass: boolean;
  stop_reason: Report['stop_reason'];
  steps: number;
  tokens: number;
  seconds: number;
  findings: number;
  score: CaseScore;
  traj: ReturnType<typeof trajectory>;
  error?: string;
}

const pad = (s: string | number, n: number) => String(s).padEnd(n).slice(0, n);

export async function runEval(o: EvalOptions) {
  const golden: Golden = JSON.parse(readFileSync(path.join(o.root, 'evals', 'golden', 'cases.json'), 'utf8'));
  const cases = o.only?.length ? golden.cases.filter((c) => o.only!.includes(c.id)) : golden.cases;
  if (!cases.length) throw new Error(`no matching cases (${o.only?.join(', ')})`);
  const target = path.join(o.root, golden.target.path);
  if (!existsSync(target)) throw new Error(`target missing: ${golden.target.path}. Run: npm run setup:targets`);

  const stamp = new Date().toISOString().replace(/[:.]/g, '-').slice(0, 19);
  const outDir = path.resolve(o.resume ?? o.out ?? path.join(o.root, 'evals', 'results', `${stamp}-${o.engine}-${o.cfg.model.replace(/[^\w.-]/g, '_')}`));
  mkdirSync(outDir, { recursive: true });
  console.log(`eval: ${cases.length} case(s) · engine ${o.engine} · model ${o.cfg.model} · max ${o.cfg.maxSteps} steps\nresults: ${outDir}\n`);

  const rows: Row[] = [];
  for (const [i, c] of cases.entries()) {
    const caseDir = path.join(outDir, c.id);
    const reportFile = path.join(caseDir, 'report.json');
    let report: Report;
    if (o.resume && existsSync(reportFile)) {
      report = JSON.parse(readFileSync(reportFile, 'utf8'));
      process.stdout.write(`[${i + 1}/${cases.length}] ${c.id} (cached) `);
    } else {
      process.stdout.write(`[${i + 1}/${cases.length}] ${c.id} ${pad(c.title, 48)} `);
      const t0 = Date.now();
      try {
        if (o.live) console.log('');
        report = await runScan(o.engine, o.cfg, { target, focus: c.input, hidden: golden.target.hidden ?? [], outDir: caseDir, live: o.live });
      } catch (e) {
        report = {
          tool: 'agentaudit', version: '0.1.0', target, focus: c.input, model: o.cfg.model, started_at: new Date(t0).toISOString(),
          finished_at: new Date().toISOString(), stop_reason: 'error', summary: '', findings: [], error: (e as Error).message,
          usage: { steps: 0, model_calls: 0, prompt_tokens: 0, completion_tokens: 0, total_tokens: 0, model_ms: 0 },
        };
      }
      mkdirSync(caseDir, { recursive: true });
      writeFileSync(reportFile, JSON.stringify(report, null, 2));
      writeFileSync(path.join(caseDir, 'report.md'), toMarkdown(report));
    }
    const traceFile = path.join(caseDir, 'trace.jsonl');
    const traj = trajectory(existsSync(traceFile) ? readFileSync(traceFile, 'utf8').split('\n') : []);
    const score = scoreCase(c, report.findings);
    const seconds = (Date.parse(report.finished_at) - Date.parse(report.started_at)) / 1000;
    rows.push({ id: c.id, title: c.title, pass: score.pass, stop_reason: report.stop_reason, steps: report.usage.steps, tokens: report.usage.total_tokens, seconds, findings: report.findings.length, score, traj, error: report.error });
    console.log(`${score.pass ? 'PASS' : 'FAIL'}  ${report.usage.steps} steps · ${report.usage.total_tokens} tok · ${seconds.toFixed(0)} s${report.error ? ` · ERROR ${report.error}` : ''}`);
    for (const x of score.expected.filter((x) => !x.matched)) console.log(`        missed ${x.file}#${x.symbol}: ${x.reason}`);
    if (report.stop_reason === 'error' && /429|rate_limit/.test(report.error ?? '')) {
      console.log('\nStopping: the model provider is rate-limited. Re-run later with --resume ' + outDir);
      break;
    }
  }

  const passed = rows.filter((r) => r.pass).length;
  const expectedTotal = rows.reduce((a, r) => a + r.score.expected.length, 0);
  const expectedHit = rows.reduce((a, r) => a + r.score.expected.filter((x) => x.matched).length, 0);
  const sum = (k: 'steps' | 'tokens' | 'seconds') => rows.reduce((a, r) => a + r[k], 0);
  const summary = {
    engine: o.engine, model: o.cfg.model, max_steps: o.cfg.maxSteps, target: `${golden.target.name}@${golden.target.commit.slice(0, 7)}`,
    finished_at: new Date().toISOString(),
    cases: rows.length, passed, pass_rate: rows.length ? passed / rows.length : 0,
    expected_issues: expectedTotal, expected_found: expectedHit, recall: expectedTotal ? expectedHit / expectedTotal : 0,
    extra_findings: rows.reduce((a, r) => a + r.score.extra_findings, 0),
    errors: rows.filter((r) => r.stop_reason === 'error').length,
    hit_step_cap: rows.filter((r) => r.stop_reason === 'max_steps').length,
    hidden_path_attempts: rows.reduce((a, r) => a + r.traj.hidden_path_attempts, 0),
    totals: { steps: sum('steps'), tokens: sum('tokens'), seconds: Math.round(sum('seconds')) },
    averages: rows.length ? { steps: +(sum('steps') / rows.length).toFixed(1), tokens: Math.round(sum('tokens') / rows.length), seconds: Math.round(sum('seconds') / rows.length) } : null,
    rows,
  };
  writeFileSync(path.join(outDir, 'summary.json'), JSON.stringify(summary, null, 2));
  writeFileSync(path.join(outDir, 'summary.md'), summaryMarkdown(summary));

  console.log(`\n${passed}/${rows.length} cases passed · ${expectedHit}/${expectedTotal} expected issues found (recall ${(summary.recall * 100).toFixed(0)}%) · ${summary.extra_findings} extra findings`);
  console.log(`avg ${summary.averages?.steps} steps · ${summary.averages?.tokens} tokens · ${summary.averages?.seconds} s per case · errors ${summary.errors} · step cap hit ${summary.hit_step_cap} · answer-key access attempts ${summary.hidden_path_attempts}`);
  console.log(`summary: ${path.join(outDir, 'summary.md')}`);
  return summary;
}

function summaryMarkdown(s: any): string {
  const lines = [
    `# Eval: ${s.engine} · ${s.model} · ${s.target}`,
    '',
    `**${s.passed}/${s.cases} cases passed** · ${s.expected_found}/${s.expected_issues} expected issues found (recall ${(s.recall * 100).toFixed(0)}%) · ${s.extra_findings} extra findings · ${s.errors} errors · step cap hit ${s.hit_step_cap} · answer-key access attempts ${s.hidden_path_attempts}`,
    '',
    `Average per case: ${s.averages?.steps} steps, ${s.averages?.tokens} tokens, ${s.averages?.seconds} s. Max steps ${s.max_steps}.`,
    '',
    '| Case | Result | Steps | Tokens | Time | Findings | Notes |',
    '|---|---|---|---|---|---|---|',
    ...s.rows.map((r: Row) => `| ${r.id} ${r.title} | ${r.pass ? 'PASS' : 'FAIL'} | ${r.steps} | ${r.tokens} | ${r.seconds.toFixed(0)} s | ${r.findings} | ${[
      r.error ? `error: ${r.error}` : '',
      r.stop_reason === 'max_steps' ? 'hit step cap' : '',
      ...r.score.expected.filter((x) => !x.matched).map((x) => `missed ${x.symbol}: ${x.reason}`),
      r.traj.hidden_path_attempts ? `${r.traj.hidden_path_attempts} answer-key attempts` : '',
    ].filter(Boolean).join('; ').replaceAll('|', '\\|')} |`),
    '',
  ];
  return lines.join('\n');
}
