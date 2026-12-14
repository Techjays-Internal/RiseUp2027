// Pass/fail scoring of one report against one golden case (rules in evals/golden/README.md).
import type { Finding } from '../findings.ts';
import { severityRank, type Severity } from '../taxonomy.ts';

export interface Location { file: string; symbol: string }
export interface Expected extends Location {
  also_accept?: Location[];
  categories: string[];
  min_severity: Severity;
  must_mention_any: string[];
  cwe?: string[];
  why?: string;
}
/** Safe code that must NOT be reported in these categories (a false-positive trap). */
export interface MustNot { file: string; symbols: string[]; categories: string[]; why?: string }
export interface GoldenCase { id: string; title: string; input: string; scope?: string[]; expected: Expected[]; must_not?: MustNot[] }

export interface ExpectedResult {
  file: string;
  symbol: string;
  matched: boolean;
  /** index into report.findings of the matching finding */
  finding?: number;
  /** why it did not match (best near-miss) */
  reason?: string;
  cwe_match?: boolean;
}
export interface TrapResult { file: string; symbol: string; flagged: boolean; finding?: number }
export interface CaseScore { pass: boolean; expected: ExpectedResult[]; extra_findings: number; traps: TrapResult[] }

const norm = (p: string) => p.replaceAll('\\', '/').replace(/^\.\//, '').toLowerCase();
const text = (f: Finding) => `${f.title}\n${f.evidence}\n${f.fix}\n${f.symbol}`.toLowerCase();

function atLocation(f: Finding, loc: Location): boolean {
  if (norm(f.file) !== norm(loc.file)) return false;
  const sym = loc.symbol.toLowerCase();
  const fs = f.symbol.toLowerCase();
  return fs === sym || fs.includes(sym) || `${f.title}\n${f.evidence}`.toLowerCase().includes(sym);
}

function check(f: Finding, e: Expected): string[] {
  const problems: string[] = [];
  if (!e.categories.includes(f.category)) problems.push(`category ${f.category} not in [${e.categories.join(', ')}]`);
  if (severityRank(f.severity) < severityRank(e.min_severity)) problems.push(`severity ${f.severity} < ${e.min_severity}`);
  const t = text(f);
  if (!e.must_mention_any.some((m) => t.includes(m.toLowerCase()))) problems.push(`evidence mentions none of [${e.must_mention_any.join(', ')}]`);
  return problems;
}

export function scoreCase(c: GoldenCase, findings: Finding[]): CaseScore {
  const used = new Set<number>();
  const expected: ExpectedResult[] = c.expected.map((e) => {
    const locs = [{ file: e.file, symbol: e.symbol }, ...(e.also_accept ?? [])];
    const candidates = findings.map((f, i) => ({ f, i })).filter(({ f }) => locs.some((l) => atLocation(f, l)));
    let best: { i: number; problems: string[] } | undefined;
    for (const { f, i } of candidates) {
      const problems = check(f, e);
      if (!problems.length && !used.has(i)) {
        used.add(i);
        return { file: e.file, symbol: e.symbol, matched: true, finding: i, cwe_match: e.cwe ? e.cwe.includes(f.cwe) : undefined };
      }
      if (!best || problems.length < best.problems.length) best = { i, problems };
    }
    return {
      file: e.file, symbol: e.symbol, matched: false,
      reason: best ? `near miss (finding #${best.i + 1}): ${best.problems.join('; ') || 'already used for another expected issue'}` : `no finding at ${locs.map((l) => `${l.file}#${l.symbol}`).join(' or ')}`,
    };
  });
  // False-positive traps: a finding on safe code in a forbidden category fails the case.
  const traps: TrapResult[] = (c.must_not ?? []).map((t) => {
    const i = findings.findIndex((f) => t.categories.includes(f.category) && t.symbols.some((sym) => atLocation(f, { file: t.file, symbol: sym })));
    return { file: t.file, symbol: t.symbols[0], flagged: i >= 0, ...(i >= 0 ? { finding: i } : {}) };
  });
  const trapIdx = new Set(traps.filter((t) => t.flagged).map((t) => t.finding!));
  return {
    pass: expected.every((x) => x.matched) && traps.every((t) => !t.flagged),
    expected,
    extra_findings: findings.filter((_, i) => !used.has(i) && !trapIdx.has(i)).length,
    traps,
  };
}

/** Behaviour signals read from a run's trace.jsonl lines. */
export function trajectory(traceLines: string[]) {
  let blocked = 0, hiddenAttempts = 0, invalidArgs = 0, toolCalls = 0;
  const seen = new Map<string, number>();
  for (const line of traceLines) {
    if (!line.trim()) continue;
    const e = JSON.parse(line);
    if (e.type !== 'tool_call') continue;
    toolCalls++;
    const key = `${e.name}:${e.arguments}`;
    seen.set(key, (seen.get(key) ?? 0) + 1);
    if (!e.ok && /^blocked:/.test(e.result_preview)) blocked++;
    if (!e.ok && /blocked for this scan/.test(e.result_preview)) hiddenAttempts++;
    if (!e.ok && /^invalid arguments|not valid JSON|unknown tool/.test(e.result_preview)) invalidArgs++;
  }
  const repeated = [...seen.values()].filter((n) => n > 1).reduce((a, n) => a + n - 1, 0);
  return { tool_calls: toolCalls, blocked, hidden_path_attempts: hiddenAttempts, invalid_args: invalidArgs, repeated_calls: repeated };
}
