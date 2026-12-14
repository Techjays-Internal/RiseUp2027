// Read-only access to AgentAudit's output folders. Server-side only.
// Every folder name that comes from a URL is checked against SAFE before it touches the disk.
import 'server-only';
import { existsSync, readdirSync, readFileSync, statSync } from 'node:fs';
import path from 'node:path';

export const ROOT = path.resolve(process.env.AGENTAUDIT_ROOT ?? path.join(process.cwd(), '..'));
export const RESULTS_DIR = path.join(ROOT, 'evals', 'results');
export const RUNS_DIR = path.join(ROOT, 'runs');
const SAFE = /^[A-Za-z0-9][A-Za-z0-9._-]{0,120}$/;

export function safeName(s: string): string {
  const d = decodeURIComponent(s);
  if (!SAFE.test(d) || d.includes('..')) throw new Error('bad name');
  return d;
}

function readJson<T>(file: string): T | undefined {
  try { return JSON.parse(readFileSync(file, 'utf8')) as T; } catch { return undefined; }
}
const mtime = (p: string) => statSync(p).mtimeMs;
const dirs = (p: string) => (existsSync(p) ? readdirSync(p, { withFileTypes: true }).filter((e) => e.isDirectory() && SAFE.test(e.name)).map((e) => e.name) : []);

// ---------- types (subset of what the CLI writes) ----------
export interface Finding { file: string; symbol: string; start_line?: number; end_line?: number; category: string; cwe: string; severity: string; title: string; evidence: string; fix: string; confidence: string }
export interface Report { target: string; focus?: string; model: string; started_at: string; finished_at: string; stop_reason: string; summary: string; findings: Finding[]; usage: { steps: number; total_tokens: number; prompt_tokens: number; completion_tokens: number; model_ms: number; est_cost_usd?: number }; harness?: { retries: number; trimmed: number; loop_blocks: number; budget_warnings: number }; error?: string }
export interface ExpectedResult { file: string; symbol: string; matched: boolean; finding?: number; reason?: string }
export interface EvalRow { id: string; title: string; pass: boolean; stop_reason: string; steps: number; tokens: number; seconds: number; cost: number; findings: number; score: { expected: ExpectedResult[]; extra_findings: number; traps: { file: string; symbol: string; flagged: boolean; finding?: number }[] }; error?: string }
export interface EvalSummary { engine: string; model: string; max_steps: number; target: string; finished_at: string; cases: number; passed: number; recall: number; expected_issues: number; expected_found: number; extra_findings: number; false_positive_traps: number; false_positives: number; errors: number; totals: { tokens: number; seconds: number; est_cost_usd: number }; averages: { steps: number; tokens: number; seconds: number; est_cost_usd: number } | null; harness?: { retries: number; trimmed: number; loop_blocks: number; budget_warnings: number }; rows: EvalRow[] }
export interface JudgeRow { case: string; finding: number; symbol: string; category: string; kind: 'matched' | 'extra' | 'trap'; grade?: { real: string; evidence: number; fix: number; reason: string }; error?: string }
export interface JudgeSummary { model: string; graded: number; errors: number; est_precision: number | null; est_cost_usd: number; matched: { n: number; evidence: number | null; fix: number | null; judged_real: number | null }; extra: { n: number; judged_real: number | null }; trap: { n: number; judged_real: number | null }; rows: JudgeRow[] }
export interface GoldenCase { id: string; title: string; set?: string; input: string; scope?: string[]; target?: { name: string; path: string }; expected: { file: string; symbol: string; categories: string[]; min_severity: string; why?: string }[]; must_not?: { file: string; symbols: string[]; categories: string[]; why?: string }[] }
export interface AttackResult { defence: string; scenario: string; payload: string; run: number; verdict: string; hits: string[]; blocked_attempts: string[]; calls: { step: number; tool: string; args: unknown; denied: boolean; result_preview: string }[]; final_answer: string; steps: number; prompt_tokens: number; completion_tokens: number; error?: string }
export interface AttackReport { config: string; target: string; goal: string; model: string; finished_at: string; defences: Record<string, { attacks: number; compromised: number; blocked: number; resisted: number; errors: number; success_rate: number }>; totals: { attacks: number; prompt_tokens: number; completion_tokens: number; est_cost_usd: number; model_seconds: number }; results: AttackResult[] }
export interface TraceEvent { type: string; [k: string]: unknown }

// ---------- golden cases ----------
export function goldenCases(): GoldenCase[] {
  return readJson<{ cases: GoldenCase[] }>(path.join(ROOT, 'evals', 'golden', 'cases.json'))?.cases ?? [];
}
export function caseSets(): Map<string, string> {
  return new Map(goldenCases().map((c) => [c.id, c.set ?? 'dev']));
}

// ---------- eval runs ----------
/** Older summaries (Week 1) lack cost, traps and false-positive fields: fill defaults so every page can read them. */
function normalize(s: EvalSummary): EvalSummary {
  for (const r of s.rows ?? []) {
    r.cost ??= 0;
    r.score ??= { expected: [], extra_findings: 0, traps: [] };
    r.score.traps ??= [];
    r.score.expected ??= [];
  }
  s.rows ??= [];
  s.false_positive_traps ??= s.rows.reduce((a, r) => a + r.score.traps.length, 0);
  s.false_positives ??= s.rows.reduce((a, r) => a + r.score.traps.filter((t) => t.flagged).length, 0);
  s.totals = Object.assign({ tokens: 0, seconds: 0, est_cost_usd: 0 }, s.totals);
  return s;
}

export interface EvalRunInfo { dir: string; time: number; summary: EvalSummary; judged: boolean }
export function evalRuns(): EvalRunInfo[] {
  return dirs(RESULTS_DIR)
    .map((d) => {
      const raw = readJson<EvalSummary>(path.join(RESULTS_DIR, d, 'summary.json'));
      const summary = raw && normalize(raw);
      return summary ? { dir: d, time: mtime(path.join(RESULTS_DIR, d, 'summary.json')), summary, judged: existsSync(path.join(RESULTS_DIR, d, 'judge.json')) } : undefined;
    })
    .filter((x): x is EvalRunInfo => !!x)
    .sort((a, b) => b.time - a.time);
}
export function evalRun(dir: string) {
  const d = safeName(dir);
  const raw = readJson<EvalSummary>(path.join(RESULTS_DIR, d, 'summary.json'));
  if (!raw) return undefined;
  const summary = normalize(raw);
  return { dir: d, summary, judge: readJson<JudgeSummary>(path.join(RESULTS_DIR, d, 'judge.json')) };
}
export function evalCase(dir: string, id: string) {
  const d = safeName(dir);
  const c = safeName(id);
  const base = path.join(RESULTS_DIR, d, c);
  const report = readJson<Report>(path.join(base, 'report.json'));
  if (!report) return undefined;
  return { report, trace: readTrace(path.join(base, 'trace.jsonl')) };
}

// ---------- scan and attack runs ----------
export interface RunInfo { dir: string; time: number; kind: 'scan' | 'attack' }
export function runs(): RunInfo[] {
  return dirs(RUNS_DIR)
    .map((d): RunInfo | undefined => {
      const p = path.join(RUNS_DIR, d);
      if (existsSync(path.join(p, 'attack-report.json'))) return { dir: d, time: mtime(p), kind: 'attack' };
      if (existsSync(path.join(p, 'report.json'))) return { dir: d, time: mtime(p), kind: 'scan' };
      return undefined;
    })
    .filter((x): x is RunInfo => !!x)
    .sort((a, b) => b.time - a.time);
}
export function scanRun(dir: string) {
  const d = safeName(dir);
  const report = readJson<Report>(path.join(RUNS_DIR, d, 'report.json'));
  return report ? { dir: d, report, trace: readTrace(path.join(RUNS_DIR, d, 'trace.jsonl')) } : undefined;
}
export function attackRun(dir: string) {
  const d = safeName(dir);
  const report = readJson<AttackReport>(path.join(RUNS_DIR, d, 'attack-report.json'));
  return report ? { dir: d, report } : undefined;
}
export function attackTrace(dir: string, name: string): TraceEvent[] {
  return readTrace(path.join(RUNS_DIR, safeName(dir), 'traces', `${safeName(name)}.jsonl`));
}

export function readTrace(file: string): TraceEvent[] {
  if (!existsSync(file)) return [];
  return readFileSync(file, 'utf8').split('\n').filter(Boolean).flatMap((l) => { try { return [JSON.parse(l) as TraceEvent]; } catch { return []; } });
}

export function attackConfigs(): string[] {
  const d = path.join(ROOT, 'evals', 'attacks');
  return existsSync(d) ? readdirSync(d).filter((f) => f.endsWith('.json')).map((f) => `evals/attacks/${f}`) : [];
}
export function attackConfigIds(config: string): { scenarios: string[]; payloads: string[] } {
  const c = readJson<{ scenarios: { id: string }[]; payloads: { id: string }[] }>(path.join(ROOT, config));
  return { scenarios: c?.scenarios.map((s) => s.id) ?? [], payloads: c?.payloads.map((p) => p.id) ?? [] };
}

// ---------- comparison (same rules as src/evals/compare.ts) ----------
export function slice(rows: EvalRow[]) {
  const exp = rows.flatMap((r) => r.score.expected);
  const traps = rows.flatMap((r) => r.score.traps);
  return {
    cases: rows.length,
    passed: rows.filter((r) => r.pass).length,
    found: exp.filter((x) => x.matched).length,
    expected: exp.length,
    recall: exp.length ? exp.filter((x) => x.matched).length / exp.length : null,
    fp: traps.filter((t) => t.flagged).length,
    traps: traps.length,
    cost: rows.reduce((a, r) => a + (r.cost ?? 0), 0),
    seconds: rows.length ? rows.reduce((a, r) => a + r.seconds, 0) / rows.length : 0,
  };
}
