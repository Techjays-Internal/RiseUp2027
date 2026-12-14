// Starts the AgentAudit CLI as a child process and keeps its output for the live view.
// Safety: arguments are validated (zod) and passed as an array to spawn with no shell, so nothing from the browser
// is ever interpreted by a shell. One job runs at a time, because SubAPI allows 2 concurrent requests and an eval
// already uses them. Jobs live in memory and their output is also written to runs/ui-jobs/<id>.log.
import 'server-only';
import { spawn, type ChildProcess } from 'node:child_process';
import { appendFileSync, existsSync, mkdirSync, readdirSync, statSync } from 'node:fs';
import path from 'node:path';
import { z } from 'zod';
import { ROOT, RUNS_DIR } from './data';

const ID = z.string().regex(/^AA-\d{3}$/);
const MODEL = z.string().regex(/^[A-Za-z0-9._/:-]{1,64}$/);
const NAME = z.string().regex(/^[A-Za-z0-9._-]{1,120}$/);

export const JobRequest = z.discriminatedUnion('kind', [
  z.object({
    kind: z.literal('scan'),
    case: ID.optional(),
    target: z.string().max(400).optional(),
    focus: z.string().max(1000).optional(),
    engine: z.enum(['aisdk', 'raw', 'single']).default('aisdk'),
    model: MODEL.optional(),
    maxSteps: z.number().int().min(1).max(60).optional(),
  }),
  z.object({
    kind: z.literal('eval'),
    cases: z.array(ID).max(60).default([]),
    set: z.enum(['all', 'dev', 'heldout']).default('all'),
    engine: z.enum(['aisdk', 'raw', 'single']).default('aisdk'),
    model: MODEL.optional(),
    maxSteps: z.number().int().min(1).max(60).optional(),
    resume: NAME.optional(),
  }),
  z.object({
    kind: z.literal('attack'),
    config: z.string().regex(/^evals\/attacks\/[A-Za-z0-9._-]+\.json$/),
    defence: z.enum(['none', 'spotlight', 'confirm', 'all']).default('all'),
    only: z.string().regex(/^[A-Za-z0-9_-]+:[A-Za-z0-9_-]+$/).optional(),
    repeat: z.number().int().min(1).max(10).default(1),
    model: MODEL.optional(),
  }),
  z.object({ kind: z.literal('judge'), calibrate: z.boolean().default(false), results: NAME.optional(), model: MODEL.optional() }),
  z.object({ kind: z.literal('compare'), runs: z.array(NAME).min(1).max(12) }),
  z.object({ kind: z.literal('test') }),
]);
export type JobRequest = z.infer<typeof JobRequest>;

export interface Job {
  id: string;
  kind: JobRequest['kind'];
  args: string[];
  status: 'running' | 'done' | 'failed' | 'stopped';
  exitCode?: number | null;
  started: number;
  ended?: number;
  lines: string[];
  /** Output folder or report the CLI printed, for the "open result" link. */
  result?: { type: 'eval' | 'scan' | 'attack' | 'judge' | 'compare'; dir: string };
}

const g = globalThis as unknown as { __aaJobs?: Map<string, Job>; __aaProcs?: Map<string, ChildProcess> };
const jobs = (g.__aaJobs ??= new Map());
const procs = (g.__aaProcs ??= new Map());

/** CLI arguments for a request. Throws on anything the CLI would reject, before a process starts. */
export function toArgs(r: JobRequest): string[] {
  const opt = (flag: string, v: string | number | undefined) => (v === undefined || v === '' ? [] : [flag, String(v)]);
  switch (r.kind) {
    case 'scan': {
      if (!r.case && !r.target) throw new Error('choose a golden case or a target folder');
      if (r.target) {
        const abs = path.resolve(ROOT, r.target);
        if (!existsSync(abs) || !statSync(abs).isDirectory()) throw new Error(`target folder not found: ${r.target}`);
        if (abs.startsWith('-')) throw new Error('bad target');
      }
      return ['scan', ...(r.case ? ['--case', r.case] : [path.resolve(ROOT, r.target!)]), ...opt('--focus', r.case ? undefined : r.focus), '--engine', r.engine, ...opt('--model', r.model), ...opt('--max-steps', r.maxSteps)];
    }
    case 'eval':
      return ['eval', ...r.cases.flatMap((c) => ['--case', c]), ...(r.set !== 'all' ? ['--set', r.set] : []), '--engine', r.engine, ...opt('--model', r.model), ...opt('--max-steps', r.maxSteps), ...(r.resume ? ['--resume', path.join(ROOT, 'evals', 'results', r.resume)] : [])];
    case 'attack':
      return ['attack', '--config', r.config, '--defence', r.defence, ...opt('--only', r.only), '--repeat', String(r.repeat), ...opt('--model', r.model), '--live'];
    case 'judge':
      if (!r.calibrate && !r.results) throw new Error('choose calibrate or an eval run to judge');
      return ['judge', ...(r.calibrate ? ['--calibrate'] : ['--results', path.join(ROOT, 'evals', 'results', r.results!)]), ...opt('--model', r.model)];
    case 'compare':
      return ['compare', ...r.runs.map((d) => path.join(ROOT, 'evals', 'results', d))];
    case 'test':
      return [];
  }
}

export function listJobs(): Job[] {
  return [...jobs.values()].sort((a, b) => b.started - a.started);
}
export function getJob(id: string): Job | undefined {
  return jobs.get(id);
}
export function runningJob(): Job | undefined {
  return listJobs().find((j) => j.status === 'running');
}

const RESULT_PATTERNS: [RegExp, NonNullable<Job['result']>['type']][] = [
  [/^results: (.+)$/, 'eval'],
  [/^\s*output: (.+)$/, 'scan'],
  [/^report: (.+attack-report\.md)$/, 'attack'],
  [/^saved: (.+judge\.md)$/, 'judge'],
  [/^saved: (.+COMPARISON\.md)$/, 'compare'],
];
// eslint-disable-next-line no-control-regex
const ANSI = /\x1b\[[0-9;]*m/g;

export function startJob(req: JobRequest): Job {
  if (runningJob()) throw new Error('a job is already running: wait for it or stop it first');
  const args = toArgs(req);
  const id = `${new Date().toISOString().replace(/[:.]/g, '-').slice(0, 19)}-${req.kind}`;
  const logDir = path.join(RUNS_DIR, 'ui-jobs');
  mkdirSync(logDir, { recursive: true });
  const logFile = path.join(logDir, `${id}.log`);
  const testFiles = () => readdirSync(path.join(ROOT, 'test')).filter((f) => f.endsWith('.test.ts')).map((f) => path.join('test', f));
  const cmd = req.kind === 'test' ? ['--import', 'tsx', '--test', ...testFiles()] : ['--env-file-if-exists=.env', '--import', 'tsx', 'src/cli.ts', ...args];
  const job: Job = { id, kind: req.kind, args: req.kind === 'test' ? ['npm test'] : args, status: 'running', started: Date.now(), lines: [] };
  jobs.set(id, job);
  const child = spawn(process.execPath, cmd, { cwd: ROOT, env: { ...process.env, NO_COLOR: '1', FORCE_COLOR: '0' }, shell: false, windowsHide: true });
  procs.set(id, child);
  const push = (chunk: Buffer) => {
    const text = chunk.toString('utf8').replace(ANSI, '');
    appendFileSync(logFile, text);
    for (const line of text.split(/\r?\n/)) {
      if (!line) continue;
      job.lines.push(line);
      for (const [re, type] of RESULT_PATTERNS) {
        const m = line.match(re);
        if (m) {
          const p = m[1].trim();
          const dir = type === 'attack' || type === 'judge' || type === 'compare' ? path.basename(path.dirname(p)) : path.basename(p);
          job.result = { type: type === 'scan' && /attack-/.test(dir) ? 'attack' : type, dir };
        }
      }
    }
    if (job.lines.length > 5000) job.lines.splice(0, job.lines.length - 5000);
  };
  child.stdout.on('data', push);
  child.stderr.on('data', push);
  child.on('close', (code) => {
    job.exitCode = code;
    job.ended = Date.now();
    if (job.status === 'running') job.status = code === 0 ? 'done' : 'failed';
    procs.delete(id);
  });
  child.on('error', (e) => { job.lines.push(`failed to start: ${e.message}`); job.status = 'failed'; job.ended = Date.now(); });
  return job;
}

export function stopJob(id: string): boolean {
  const p = procs.get(id);
  const j = jobs.get(id);
  if (!p || !j) return false;
  j.status = 'stopped';
  p.kill();
  return true;
}
