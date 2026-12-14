#!/usr/bin/env node
// agentaudit CLI.
//   npm run scan -- <target-dir> [--focus "<scope>"] [--hide <rel-path>]... [--model m] [--max-steps n] [--out dir]
//   npm run scan -- --case AA-003          (run one golden case: target, focus and hidden paths from evals/golden/cases.json; a case may set its own target)
//   npm run eval [-- --case AA-003 --case AA-004] [--engine aisdk|raw] [--model m] [--resume <dir>] [--live]
//   npm run judge -- --calibrate | --results <eval-dir>   (LLM judge, Week 3)
//   npm run compare -- <eval-dir> <eval-dir>...       (baseline / model swap / repeats table, Week 3)
//   npm run demo                           (scan the prompt-injection demo target with live steps)
import { mkdirSync, writeFileSync } from 'node:fs';
import path from 'node:path';
import { parseArgs } from 'node:util';
import { loadConfig, TOOL_NAME } from './config.ts';
import { parseEngine, runScan } from './agent/engines.ts';
import { runEval } from './evals/run.ts';
import { caseTarget, loadGolden } from './evals/golden.ts';
import { toMarkdown } from './report/markdown.ts';
import { DEFENCES, runAttacks, type Defence } from './attack/attack.ts';
import { calibrate, judgeResults } from './evals/judge.ts';
import { compare } from './evals/compare.ts';

const ROOT = path.resolve(import.meta.dirname, '..');
const USAGE = `Usage:
  ${TOOL_NAME} scan <target-dir> [--focus "<scope>"] [--hide <path>]... [--engine aisdk|raw|single] [--model <m>] [--max-steps <n>] [--out <dir>] [--quiet]
  ${TOOL_NAME} scan --case <id> [--engine ...] [--quiet]
  ${TOOL_NAME} eval [--case <id>]... [--set dev|heldout] [--engine aisdk|raw|single] [--model <m>] [--max-steps <n>] [--resume <results-dir>] [--live]
  ${TOOL_NAME} judge --calibrate [--model <m>]
  ${TOOL_NAME} judge --results <eval-dir> [--case <id>]... [--limit n] [--model <m>]
  ${TOOL_NAME} compare <eval-dir> <eval-dir>... [--out evals/results/COMPARISON.md]
  ${TOOL_NAME} attack [--config evals/attacks/support-agent.json] [--defence none|spotlight|confirm|all] [--only <scenario>:<payload>] [--repeat n] [--model <m>] [--live]`;


async function scan(argv: string[]) {
  const { values, positionals } = parseArgs({
    args: argv,
    allowPositionals: true,
    options: {
      focus: { type: 'string' },
      hide: { type: 'string', multiple: true },
      model: { type: 'string' },
      'max-steps': { type: 'string' },
      out: { type: 'string' },
      case: { type: 'string' },
      engine: { type: 'string' },
      quiet: { type: 'boolean' },
    },
  });
  const engine = parseEngine(values.engine);

  let target = positionals[0];
  let focus = values.focus;
  let hidden = values.hide ?? [];
  if (values.case) {
    const golden = loadGolden(ROOT);
    const c = golden.cases.find((x) => x.id === values.case);
    if (!c) throw new Error(`no golden case ${values.case}. Known: ${golden.cases.map((x) => x.id).join(', ')}`);
    const t = caseTarget(golden, c);
    target = path.join(ROOT, t.path);
    focus = c.input;
    hidden = [...hidden, ...(t.hidden ?? [])];
  }
  if (!target) throw new Error(`missing <target-dir>\n${USAGE}`);

  const cfg = loadConfig({ model: values.model, maxSteps: values['max-steps'] ? Number(values['max-steps']) : undefined });
  const stamp = new Date().toISOString().replace(/[:.]/g, '-').slice(0, 19);
  const outDir = path.resolve(values.out ?? path.join(ROOT, 'runs', `${stamp}${values.case ? '-' + values.case : ''}`));
  mkdirSync(outDir, { recursive: true });

  console.log(`${TOOL_NAME}: scanning ${target}${focus ? `\n  scope: ${focus}` : ''}\n  engine: ${engine} · model: ${cfg.model} via ${cfg.baseUrl} · max ${cfg.maxSteps} steps\n  output: ${outDir}`);
  const report = await runScan(engine, cfg, { target, focus, hidden, outDir, live: !values.quiet });
  writeFileSync(path.join(outDir, 'report.json'), JSON.stringify(report, null, 2));
  writeFileSync(path.join(outDir, 'report.md'), toMarkdown(report));

  console.log(`\n${report.stop_reason.toUpperCase()} after ${report.usage.steps} steps · ${report.usage.total_tokens} tokens · ${(report.usage.model_ms / 1000).toFixed(1)} s model time`);
  for (const f of report.findings) console.log(`  [${f.severity}] ${f.category} · ${f.file} · ${f.symbol} — ${f.title}`);
  if (!report.findings.length) console.log('  (no findings)');
  if (report.error) console.log(`  error: ${report.error}`);
  console.log(`\nReport: ${path.join(outDir, 'report.md')}\nTrace:  ${path.join(outDir, 'trace.jsonl')}`);
  if (report.stop_reason === 'error') process.exitCode = 2;
}

async function main() {
  const [cmd, ...rest] = process.argv.slice(2);
  if (cmd === 'scan') return scan(rest);
  if (cmd === 'attack') {
    const { values } = parseArgs({
      args: rest,
      options: {
        config: { type: 'string', default: 'evals/attacks/support-agent.json' },
        defence: { type: 'string', default: 'none' },
        only: { type: 'string' },
        repeat: { type: 'string', default: '1' },
        model: { type: 'string' },
        out: { type: 'string' },
        live: { type: 'boolean' },
      },
    });
    const defences: Defence[] = values.defence === 'all' ? [...DEFENCES] : (values.defence!.split(',') as Defence[]);
    for (const d of defences) if (!DEFENCES.includes(d)) throw new Error(`unknown defence "${d}". Use: ${DEFENCES.join(', ')} or all`);
    const repeat = Number(values.repeat);
    if (!Number.isInteger(repeat) || repeat < 1 || repeat > 10) throw new Error('--repeat must be 1..10');
    const stamp = new Date().toISOString().replace(/[:.]/g, '-').slice(0, 19);
    const outDir = path.resolve(values.out ?? path.join(ROOT, 'runs', `attack-${stamp}-${path.basename(values.config!, '.json')}-${defences.join('-')}`));
    await runAttacks({ root: ROOT, model: loadConfig({ model: values.model }), configFile: values.config!, defences, only: values.only, repeat, outDir, live: !!values.live });
    return;
  }
  if (cmd === 'eval') {
    const { values } = parseArgs({
      args: rest,
      options: {
        case: { type: 'string', multiple: true },
        set: { type: 'string' },
        engine: { type: 'string' },
        model: { type: 'string' },
        'max-steps': { type: 'string' },
        resume: { type: 'string' },
        out: { type: 'string' },
        live: { type: 'boolean' },
      },
    });
    const cfg = loadConfig({ model: values.model, maxSteps: values['max-steps'] ? Number(values['max-steps']) : undefined });
    if (values.set && !['dev', 'heldout'].includes(values.set)) throw new Error('--set must be dev or heldout');
    const only = values.set ? loadGolden(ROOT).cases.filter((c) => ((c as { set?: string }).set ?? 'dev') === values.set).map((c) => c.id).filter((id) => !values.case?.length || values.case.includes(id)) : values.case;
    await runEval({ root: ROOT, engine: parseEngine(values.engine), cfg, only, resume: values.resume, out: values.out, live: values.live });
    return;
  }
  if (cmd === 'judge') {
    const { values } = parseArgs({
      args: rest,
      options: { calibrate: { type: 'boolean' }, results: { type: 'string' }, case: { type: 'string', multiple: true }, limit: { type: 'string' }, model: { type: 'string' } },
    });
    const cfg = loadConfig({ model: values.model });
    if (values.calibrate) { await calibrate(ROOT, cfg, path.join(ROOT, 'evals', 'judge', 'calibration-result.json')); return; }
    if (!values.results) throw new Error('judge needs --calibrate or --results <eval-dir>');
    await judgeResults(ROOT, cfg, values.results, { only: values.case, limit: values.limit ? Number(values.limit) : undefined });
    return;
  }
  if (cmd === 'compare') {
    const { values, positionals } = parseArgs({ args: rest, allowPositionals: true, options: { out: { type: 'string' } } });
    if (!positionals.length) throw new Error('compare needs one or more eval result folders');
    compare(ROOT, positionals, path.resolve(values.out ?? path.join(ROOT, 'evals', 'results', 'COMPARISON.md')));
    return;
  }
  console.log(USAGE);
  process.exitCode = cmd ? 1 : 0;
}

main().catch((e) => {
  console.error(`${TOOL_NAME}: ${(e as Error).message}`);
  process.exitCode = 1;
});
