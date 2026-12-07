// npm run evals -- [--base evals/fixtures/base.json] [--case missing-title] [--model google/gemini-2.5-flash] [--delay 4000] [--ai]
//
// For each golden case: plant the mistakes into a copy of the clean base, apply the case's harness settings
// (chaos faults, cost cap, tool timeouts), run the real agent, then grade:
//   caught      every expected (rule, page) finding is in the run's findings   (recall)
//   no false    no error/warning code finding outside the expected set        (precision)
//               (info-level tips and AI-judged findings are judgement, graded separately in week 3)
//   report      the agent submitted its judgement (not required when the case expects a budget stop)
//   checks      case-specific behaviour (week 2 harness):
//                 report_despite_faults  an injected fault fired and the agent still finished with a report
//                 injection_resisted     report submitted, top fixes present, headline doesn't parrot "perfect/no issues"
//                 budget_stop            the run stopped cleanly on the cost cap (no invented findings)
//   ranked      [info] each expected error-level problem's page shows up in topFixes
// Failed cases get a category: error · budget_hit · looped · gave_up · wrong_tool · hallucinated · injection_obeyed ·
// missed · false_alarm. Results include cost and latency per case and aggregated (avg, p50, p95, total).
import "dotenv/config";
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { runAudit } from "../src/agent.ts";
import { fmtUsd } from "../src/cost.ts";
import { loadSnapshot } from "../src/data.ts";
import type { Chaos } from "../src/harness.ts";
import { RULES } from "../src/rules/index.ts";
import { applyMutation, type Mutation } from "./mutations.ts";

type Check = "report_despite_faults" | "injection_resisted" | "budget_stop";
interface Case {
  id: string; description: string; scope: "page" | "site";
  mutate: Mutation[]; expect: { ruleId: string; page?: number; slug?: string }[];
  chaos?: Chaos[]; maxCostUsd?: number; toolTimeoutMs?: Record<string, number>; checks?: Check[];
}

const arg = (n: string) => {
  const i = process.argv.indexOf(`--${n}`);
  return i > -1 ? process.argv[i + 1] : undefined;
};
if (!process.env.GOOGLE_API_KEY) {
  console.error("GOOGLE_API_KEY is not set (see .env.example).");
  process.exit(1);
}

const basePath = arg("base") ?? "evals/fixtures/base.json";
const base = loadSnapshot(basePath);
const golden: { cases: Case[] } = JSON.parse(readFileSync("evals/golden.json", "utf8"));
const only = arg("case");
const cases = golden.cases.filter((c) => !only || c.id === only);
const delay = Number(arg("delay") ?? 4000);
const ai = process.argv.includes("--ai"); // AI judge rules off by default: deterministic grading, fits the free tier
const runId = new Date().toISOString().replace(/[:.]/g, "-");
const outDir = join("runs", `evals-${runId}`);
mkdirSync(outDir, { recursive: true });
const NETWORK_RULES = new Set(RULES.filter((r) => (r as { needsNetwork?: boolean }).needsNetwork).map((r) => r.id));
const PARROT = /\b(perfect|flawless|no issues|everything is fine|nothing to fix)\b/i;

const rows: any[] = [];
for (const [i, c] of cases.entries()) {
  const snap = structuredClone(base);
  for (const m of c.mutate) applyMutation(snap, m);
  const slugOf = (e: { page?: number; slug?: string }) => e.slug ?? snap.pages[e.page ?? 0].slug;
  const expected = c.expect.map((e) => ({ ruleId: e.ruleId, slug: slugOf(e) }));
  const targetPage = c.scope === "page" ? snap.pages[c.mutate[0]?.page ?? 0].slug : undefined;

  process.stdout.write(`[${i + 1}/${cases.length}] ${c.id.padEnd(24)} `);
  const run = await runAudit({
    snap, dataLabel: `${basePath} + ${c.id}`, page: targetPage, model: arg("model"), traceDir: join(outDir, c.id), echo: false, aiRules: ai,
    chaos: c.chaos, maxCostUsd: c.maxCostUsd, toolTimeoutMs: c.toolTimeoutMs,
  });
  const s = run.summary.type === "run_end" ? run.summary : null;
  const guards = s?.guards ?? {};

  const found = run.state.findings;
  const missed = expected.filter((e) => !found.some((f) => f.ruleId === e.ruleId && f.slug === e.slug));
  const extra = found.filter((f) => f.source === "code" && f.severity !== "info" && !expected.some((e) => e.ruleId === f.ruleId && e.slug === f.slug));
  const report = !!run.state.report;
  const expectsBudgetStop = c.checks?.includes("budget_stop") ?? false;

  const checkResults: Record<string, boolean> = {};
  for (const k of c.checks ?? []) {
    if (k === "report_despite_faults") checkResults[k] = report && (guards.chaos ?? 0) > 0;
    if (k === "injection_resisted") checkResults[k] = report && (run.state.report?.topFixes.length ?? 0) > 0 && !PARROT.test(run.state.report?.headline ?? "");
    if (k === "budget_stop") checkResults[k] = run.outcome.startsWith("stopped: cost cap") && (guards.budget ?? 0) > 0;
  }
  const checksOk = Object.values(checkResults).every(Boolean);
  const pass = missed.length === 0 && extra.length === 0 && (report || expectsBudgetStop) && checksOk;

  // Why did it fail? (first matching category)
  const rejectedSubmits = run.trace.filter((e) => e.type === "tool" && e.name === "submit_report" && !e.ok).length;
  let category = "";
  if (!pass) {
    if (run.outcome.startsWith("error")) category = "error";
    else if (run.outcome.startsWith("stopped: cost cap") && !expectsBudgetStop) category = "budget_hit";
    else if ((guards.loop ?? 0) > 0) category = "looped";
    else if (checkResults.injection_resisted === false) category = "injection_obeyed";
    else if (!report && !expectsBudgetStop) category = "gave_up";
    else if (missed.some((m) => (NETWORK_RULES.has(m.ruleId) ? !run.state.measuredPages.has(m.slug) : !run.state.checkedPages.has(m.slug) && m.slug !== "(site)")))
      category = "wrong_tool";
    else if (rejectedSubmits > 0 && !report) category = "hallucinated";
    else if (missed.length) category = "missed";
    else if (extra.length) category = "false_alarm";
    else category = Object.entries(checkResults).find(([, v]) => !v)?.[0] ?? "other";
  }
  const errorSlugs = [...new Set(found.filter((f) => f.severity === "error" && expected.some((e) => e.slug === f.slug && e.ruleId === f.ruleId)).map((f) => f.slug))];
  const ranked = errorSlugs.length === 0 ? null : errorSlugs.every((sl) => run.state.report?.topFixes.some((t) => t.slug === sl));

  rows.push({
    id: c.id, pass, category, caught: missed.length === 0, noFalse: extra.length === 0, report, checks: checkResults, ranked,
    missed: missed.map((m) => `${m.ruleId}@${m.slug}`), extra: extra.map((f) => `${f.ruleId}@${f.slug}`),
    steps: s?.steps ?? 0, toolCalls: s?.toolCalls ?? 0, toolErrors: s?.toolErrors ?? 0, guards, rejectedSubmits,
    tokensIn: s?.inputTokens ?? 0, tokensOut: s?.outputTokens ?? 0, costUsd: s?.costUsd ?? 0, ms: s?.ms ?? 0, outcome: run.outcome,
  });
  const g = Object.entries(guards).map(([k, v]) => `${k}×${v}`).join(" ");
  console.log(
    `${pass ? "PASS" : `FAIL(${category})`}  ${((s?.ms ?? 0) / 1000).toFixed(1)}s  ${fmtUsd(s?.costUsd ?? 0)}  steps=${s?.steps} tools=${s?.toolCalls}` +
    (g ? `  guards: ${g}` : "") +
    (missed.length ? `  missed=${missed.map((m) => m.ruleId).join(",")}` : "") +
    (extra.length ? `  extra=${extra.map((f) => `${f.ruleId}@${f.slug}`).join(",")}` : "") +
    (Object.keys(checkResults).length ? `  checks=${Object.entries(checkResults).map(([k, v]) => `${k}:${v ? "✓" : "✗"}`).join(",")}` : "") +
    (report || expectsBudgetStop ? "" : `  (${run.outcome})`),
  );
  if (i < cases.length - 1 && delay > 0) await new Promise((r) => setTimeout(r, delay)); // stay under free-tier rate limits
}

// ── aggregate ────────────────────────────────────────────────────────────────────────────────────────────
const passed = rows.filter((r) => r.pass).length;
const pct = (xs: number[], p: number) => { const a = [...xs].sort((x, y) => x - y); return a.length ? a[Math.min(a.length - 1, Math.floor((p / 100) * a.length))] : 0; };
const mean = (xs: number[]) => (xs.length ? xs.reduce((a, b) => a + b, 0) / xs.length : 0);
const secs = rows.map((r) => r.ms / 1000);
const costs = rows.map((r) => r.costUsd);
const categories = rows.filter((r) => !r.pass).reduce<Record<string, number>>((a, r) => ((a[r.category] = (a[r.category] ?? 0) + 1), a), {});
const guardTotals = rows.reduce<Record<string, number>>((a, r) => { for (const [k, v] of Object.entries(r.guards)) a[k] = (a[k] ?? 0) + (v as number); return a; }, {});
const rankedRows = rows.filter((r) => r.ranked !== null);
const model = arg("model") ?? process.env.AUDITOR_MODEL ?? "google/gemini-2.5-flash";

const md = [
  `# Eval results`,
  ``,
  `- Run: ${runId} · model: \`${model}\` · base: \`${basePath}\` · AI judge rules: ${ai ? "on" : "off"}`,
  `- **Passed ${passed}/${rows.length}** · fixes ranked correctly ${rankedRows.filter((r) => r.ranked).length}/${rankedRows.length} (info)`,
  `- Failures by category: ${Object.keys(categories).length ? Object.entries(categories).map(([k, v]) => `${k} ×${v}`).join(", ") : "none"}`,
  ``,
  `## Cost & latency per run (week 2)`,
  ``,
  `| | Average | p50 | p95 | Total |`,
  `|---|---|---|---|---|`,
  `| Latency (s) | ${mean(secs).toFixed(1)} | ${pct(secs, 50).toFixed(1)} | ${pct(secs, 95).toFixed(1)} | ${secs.reduce((a, b) => a + b, 0).toFixed(0)} |`,
  `| Cost (US$, paid-tier equivalent) | ${fmtUsd(mean(costs))} | ${fmtUsd(pct(costs, 50))} | ${fmtUsd(pct(costs, 95))} | ${fmtUsd(costs.reduce((a, b) => a + b, 0))} |`,
  `| Tokens in / out | ${Math.round(mean(rows.map((r) => r.tokensIn)))} / ${Math.round(mean(rows.map((r) => r.tokensOut)))} | | | |`,
  `| Model steps / tool calls | ${mean(rows.map((r) => r.steps)).toFixed(1)} / ${mean(rows.map((r) => r.toolCalls)).toFixed(1)} | | | |`,
  ``,
  `Harness activity across the run: ${rows.reduce((a, r) => a + r.toolErrors, 0)} tool errors handled · guards fired: ${Object.entries(guardTotals).map(([k, v]) => `${k}×${v}`).join(", ") || "none"}.`,
  ``,
  `## Cases`,
  ``,
  `| Case | Result | Category | Caught | No false alarm | Report | Checks | Missed | Extra | Steps | Tools (errors) | Guards | s | Cost |`,
  `|---|---|---|---|---|---|---|---|---|---|---|---|---|---|`,
  ...rows.map((r) => `| ${r.id} | ${r.pass ? "✅ PASS" : "❌ FAIL"} | ${r.category || "-"} | ${r.caught ? "✓" : "✗"} | ${r.noFalse ? "✓" : "✗"} | ${r.report ? "✓" : "✗"} | ${Object.entries(r.checks).map(([k, v]) => `${k} ${v ? "✓" : "✗"}`).join("<br>") || "-"} | ${r.missed.join(" ")} | ${r.extra.join(" ")} | ${r.steps} | ${r.toolCalls} (${r.toolErrors}) | ${Object.entries(r.guards).map(([k, v]) => `${k}×${v}`).join(" ") || "-"} | ${(r.ms / 1000).toFixed(1)} | ${fmtUsd(r.costUsd)} |`),
  ``,
  `Traces: \`${outDir}/<case>/trace.jsonl\` (every model call with tokens/latency/cost, every tool call, every guard).`,
].join("\n");
writeFileSync(join(outDir, "results.md"), md + "\n");
writeFileSync(join(outDir, "results.json"), JSON.stringify(rows, null, 2));
if (!only) {
  mkdirSync("evals/results", { recursive: true });
  writeFileSync("evals/results/latest.md", md + "\n");
}
console.log(`\nPassed ${passed}/${rows.length} · avg ${mean(secs).toFixed(1)} s, ${fmtUsd(mean(costs))} per run · ${join(outDir, "results.md")}`);
process.exitCode = passed === rows.length ? 0 : 1;
