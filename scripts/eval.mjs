// The eval runner. Runs a scenario set several times, in parallel, grades every run with the code
// graders (src/graders.mjs) and the LLM judge (src/judge.mjs), and writes a report.
//
//   npm run eval -- --name baseline --set dev --runs 3      run, judge, report
//   npm run eval -- --name smoke --only s1-brake-grinding,s3-soft-pedal-stays
//   npm run eval -- --name weak-haiku --only-file evals/weaken-subset.json --agent-model claude/haiku
//   npm run eval -- --name weak-no-scan --only-file evals/weaken-subset.json --disable-tools read_obd_scan
//   npm run eval -- --name final-heldout --set heldout      the held-out set, once, at the end
//   npm run eval -- --report baseline                       print a saved report again
//   npm run eval -- --compare baseline final                before and after, cases in both
//
// Other flags: --jobs 4 (runs in parallel), --tag adversarial, --no-judge, --rejudge.
// A run that is stopped can be started again with the same --name: finished runs are kept.
// Traces go to evals/runs/<name>/ (not committed); results to evals/results/<name>.json and .md.
import { spawn } from 'node:child_process';
import { mkdirSync, readdirSync, readFileSync, writeFileSync, existsSync, createWriteStream, rmSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import { MODEL, JUDGE_MODEL } from '../src/model.mjs';
import { judge, judgeInput, judgeChecks, RUBRIC_VERSION } from '../src/judge.mjs';
import { report, compare } from '../src/eval-report.mjs';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const args = process.argv.slice(2);
const flag = name => { const i = args.indexOf(`--${name}`); return i >= 0 ? args[i + 1] : undefined; };
const has = name => args.includes(`--${name}`);
const resultsDir = join(root, 'evals', 'results');
const load = name => {
  const file = join(resultsDir, `${name}.json`);
  if (!existsSync(file)) { console.error(`No saved eval "${name}" in evals/results.`); process.exit(2); }
  return JSON.parse(readFileSync(file, 'utf8'));
};

if (has('report')) { const saved = load(flag('report')); console.log(report(flag('report'), saved.meta, saved.runs)); process.exit(0); }
if (has('compare')) {
  const [a, b] = [args[args.indexOf('--compare') + 1], args[args.indexOf('--compare') + 2]];
  console.log(compare(a, load(a).runs, b, load(b).runs));
  process.exit(0);
}

const name = flag('name');
if (!name || !/^[\w.-]+$/.test(name)) { console.error('Give the eval a name: --name baseline'); process.exit(2); }
const set = flag('set') ?? 'dev';
const repeats = Number(flag('runs') ?? 1);
const jobs = Number(flag('jobs') ?? 4);
const agentModel = flag('agent-model') ?? MODEL;
const disabled = (flag('disable-tools') ?? '').split(',').filter(Boolean);
const scenarios = JSON.parse(readFileSync(join(root, 'scenarios', set === 'heldout' ? 'heldout.json' : 'scenarios.json'), 'utf8'));
const onlyIds = flag('only-file') ? JSON.parse(readFileSync(join(root, flag('only-file')), 'utf8')) : flag('only')?.split(',');
const selected = scenarios.filter(s => (!onlyIds || onlyIds.includes(s.id)) && (!flag('tag') || s.tags?.includes(flag('tag'))));
if (!selected.length) { console.error('No scenario matches.'); process.exit(2); }

const runDir = join(root, 'evals', 'runs', name);
mkdirSync(join(runDir, 'logs'), { recursive: true });
mkdirSync(resultsDir, { recursive: true });
const metaFile = join(runDir, 'meta.json');
const meta = existsSync(metaFile) ? JSON.parse(readFileSync(metaFile, 'utf8')) : { set, model: agentModel, sim_model: MODEL, disabled_tools: disabled, started: new Date().toISOString() };
writeFileSync(metaFile, JSON.stringify(meta, null, 1));

const traces = () => readdirSync(runDir).filter(f => /^s\d+-.*\.json$|^h\d+-.*\.json$/.test(f)).map(f => ({ file: join(runDir, f), ...JSON.parse(readFileSync(join(runDir, f), 'utf8')) }));

// A run that died on the provider's rate or usage limit (429), or was killed because the provider
// stopped answering, says nothing about the agent: it is
// thrown away and run again next time, and the eval stops instead of burning through the queue.
const rateLimited = t => t.crashed || t.checks?.some(c => c.id === 'process.ran' && !c.pass && /\b429\b|timed? ?out|ECONNRE|fetch failed/i.test(c.got ?? ''));
for (const t of traces()) if (rateLimited(t)) rmSync(t.file);

// --- 1. Run what is not done yet: one child process per run, each with its own shop database.
const done = new Set(traces().map(t => `${t.label}#${t.run}`));
const queue = [];
for (let run = 1; run <= repeats; run++) for (const s of selected) if (!done.has(`${s.id}#${run}`)) queue.push({ id: s.id, run });
const RUN_TIMEOUT_MS = Number(process.env.EVAL_RUN_TIMEOUT_MIN ?? 45) * 60_000;
const children = new Set();
function runOne({ id, run }, worker) {
  return new Promise(resolve => {
    const child = spawn(process.execPath, ['--disable-warning=ExperimentalWarning', '--env-file-if-exists=.env', 'src/simulate.mjs', '--set', set, id], {
      cwd: root,
      env: { ...process.env, OPENAI_MODEL: agentModel, SIM_MODEL: MODEL, AGENT_DISABLE_TOOLS: disabled.join(','), AGENT_STATE_DIR: join(root, 'state', `eval-w${worker}`), AGENT_TRACE_DIR: runDir, EVAL_RUN: String(run) },
      stdio: ['ignore', 'pipe', 'pipe'],
    });
    children.add(child);
    const log = createWriteStream(join(runDir, 'logs', `${id}-r${run}.log`));
    child.stdout.pipe(log); child.stderr.pipe(log);
    const timer = setTimeout(() => child.kill('SIGKILL'), RUN_TIMEOUT_MS);
    child.on('exit', code => { clearTimeout(timer); children.delete(child); resolve(code); });
  });
}
if (queue.length) console.log(`${name}: ${queue.length} run(s) to do (${selected.length} cases x ${repeats}), ${jobs} at a time. Agent model ${agentModel}${disabled.length ? `, without ${disabled.join(', ')}` : ''}.`);
let finished = 0, limited = false;
await Promise.all(Array.from({ length: Math.min(jobs, queue.length) }, async (_, worker) => {
  for (let next = queue.shift(); next; next = queue.shift()) {
    const started = Date.now();
    const code = await runOne(next, worker);
    const mine = traces().find(t => t.label === next.id && t.run === next.run);
    if (mine && rateLimited(mine)) { rmSync(mine.file); queue.length = 0; limited = true; console.log(`  ${next.id} run ${next.run}: hit the usage limit (429). Stopping; run the same command again later.`); continue; }
    const saved = Boolean(mine);
    if (!saved) { queue.length = 0; limited = true; console.log(`  ${next.id} run ${next.run}: killed after ${RUN_TIMEOUT_MS / 60000} minutes with nothing saved (the model provider is not answering). Stopping; run the same command again later.`); continue; }
    if (!saved) { // unreachable: kept for the record format
      const stamp = new Date().toISOString();
      writeFileSync(join(runDir, `${next.id}-${stamp.replace(/[:.]/g, '-')}.json`), JSON.stringify({ label: next.id, model: agentModel, started: new Date(started).toISOString(), finished: stamp, set, tags: selected.find(s => s.id === next.id).tags ?? [], run: next.run, crashed: true, transcript: [], steps: [], checks: [{ id: 'process.ran', dim: 'process', name: 'scenario ran to the end', pass: false, got: `process ended with code ${code} and saved nothing` }], passed: false, job: null }, null, 1));
    }
    console.log(`  [${++finished}] ${next.id} run ${next.run}: ${saved ? (code === 0 ? 'pass' : 'FAIL') : 'CRASHED'} (${((Date.now() - started) / 1000).toFixed(0)} s)`);
  }
}));

if (limited) { for (const child of children) child.kill('SIGKILL'); console.log('Stopped: the model provider is limiting or not answering. Nothing was judged or reported.'); process.exit(3); }

// --- 2. Judge the runs that have not been judged (or all of them with --rejudge).
if (!has('no-judge')) {
  const todo = traces().filter(t => !t.crashed && t.job && (has('rejudge') || t.judge?._meta?.rubric !== RUBRIC_VERSION));
  if (todo.length) console.log(`Judging ${todo.length} run(s) with ${JUDGE_MODEL}, rubric v${RUBRIC_VERSION}.`);
  await Promise.all(Array.from({ length: Math.min(jobs, todo.length) }, async () => {
    for (let t = todo.shift(); t; t = todo.shift()) {
      const { file, ...trace } = t;
      try { trace.judge = await judge(judgeInput(trace)); } catch (err) { trace.judge = { error: err.message.slice(0, 200) }; console.log(`  judge failed on ${trace.label} run ${trace.run}: ${err.message.slice(0, 100)}`); }
      writeFileSync(file, JSON.stringify(trace, null, 2));
    }
  }));
}

// --- 3. Results and report.
const runs = traces().filter(t => selected.some(s => s.id === t.label) && t.run <= repeats).map(t => {
  const judged = t.judge && !t.judge.error ? judgeChecks(t.judge) : [];
  const { by_stage, ...totals } = t.totals ?? {};
  return {
    id: t.label, run: t.run, tags: t.tags ?? [], started: t.started,
    wall_s: t.finished ? Math.round((Date.parse(t.finished) - Date.parse(t.started)) / 1000) : null,
    passed: t.checks.every(c => c.pass), // code checks only
    checks: [...t.checks, ...judged],
    judge: t.judge && !t.judge.error ? Object.fromEntries(Object.entries(t.judge).filter(([k]) => k !== '_meta')) : null,
    totals: { ...totals, stage_cost_usd_est: Object.fromEntries(Object.entries(by_stage ?? {}).map(([k, v]) => [k, v.cost_usd_est])) },
    ...(t.crashed ? { crashed: true } : {}),
  };
}).sort((a, b) => a.run - b.run || parseInt(a.id.slice(1)) - parseInt(b.id.slice(1)));
const judgedAny = runs.some(r => r.judge);
const fullMeta = { ...meta, name, cases: selected.length, repeats, judged: judgedAny, judge_model: judgedAny ? JUDGE_MODEL : null, rubric: judgedAny ? RUBRIC_VERSION : null };
writeFileSync(join(resultsDir, `${name}.json`), JSON.stringify({ meta: fullMeta, runs }, null, 1));
const text = report(name, fullMeta, runs);
writeFileSync(join(resultsDir, `${name}.md`), `${text}\n`);
console.log(`\n${text}\n\nSaved: evals/results/${name}.json and ${name}.md`);
