// npm run evals -- [--base evals/fixtures/base.json] [--case missing-title] [--model google/gemini-2.5-flash] [--delay 4000] [--ai]
//
// For each golden case: plant the mistakes into a copy of the clean base, run the real agent,
// then grade:
//   caught      every expected (rule, page) finding is in the run's findings   (recall)
//   no false    no error/warning code finding outside the expected set        (precision)
//               (info-level tips and AI-judged findings are judgement, graded separately in week 3)
//   report      agent submitted its judgement via submit_report
//   ranked      [info] each expected error-level problem's page shows up in topFixes
// A case PASSES when caught + no false + report all hold.
import "dotenv/config";
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { runAudit } from "../src/agent.ts";
import { loadSnapshot } from "../src/data.ts";
import { applyMutation, type Mutation } from "./mutations.ts";

interface Case {
  id: string; description: string; scope: "page" | "site";
  mutate: Mutation[]; expect: { ruleId: string; page?: number; slug?: string }[];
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
const ai = process.argv.includes("--ai"); // AI judge rules off by default: keeps grading deterministic and fits the free tier
const runId = new Date().toISOString().replace(/[:.]/g, "-");
const outDir = join("runs", `evals-${runId}`);
mkdirSync(outDir, { recursive: true });

const rows: any[] = [];
for (const [i, c] of cases.entries()) {
  const snap = structuredClone(base);
  for (const m of c.mutate) applyMutation(snap, m);
  const slugOf = (e: { page?: number; slug?: string }) => e.slug ?? snap.pages[e.page ?? 0].slug;
  const expected = c.expect.map((e) => ({ ruleId: e.ruleId, slug: slugOf(e) }));
  const targetPage = c.scope === "page" ? snap.pages[c.mutate[0]?.page ?? 0].slug : undefined;

  process.stdout.write(`[${i + 1}/${cases.length}] ${c.id.padEnd(22)} `);
  const run = await runAudit({ snap, dataLabel: `${basePath} + ${c.id}`, page: targetPage, model: arg("model"), traceDir: join(outDir, c.id), echo: false, aiRules: ai });

  const found = run.state.findings;
  const missed = expected.filter((e) => !found.some((f) => f.ruleId === e.ruleId && f.slug === e.slug));
  const extra = found.filter((f) => f.source === "code" && f.severity !== "info" && !expected.some((e) => e.ruleId === f.ruleId && e.slug === f.slug));
  const report = !!run.state.report;
  const errorSlugs = [...new Set(found.filter((f) => f.severity === "error" && expected.some((e) => e.slug === f.slug && e.ruleId === f.ruleId)).map((f) => f.slug))];
  const ranked = errorSlugs.length === 0 ? null : errorSlugs.every((s) => run.state.report?.topFixes.some((t) => t.slug === s));
  const pass = missed.length === 0 && extra.length === 0 && report;
  const s = run.summary.type === "run_end" ? run.summary : null;

  rows.push({
    id: c.id, pass, caught: missed.length === 0, noFalse: extra.length === 0, report, ranked,
    missed: missed.map((m) => `${m.ruleId}@${m.slug}`), extra: extra.map((f) => `${f.ruleId}@${f.slug}`),
    steps: s?.steps, toolCalls: s?.toolCalls, tokensIn: s?.inputTokens, tokensOut: s?.outputTokens, ms: s?.ms, outcome: run.outcome,
  });
  console.log(
    `${pass ? "PASS" : "FAIL"}  ${((s?.ms ?? 0) / 1000).toFixed(1)}s  steps=${s?.steps} tools=${s?.toolCalls}` +
    (missed.length ? `  missed=${missed.map((m) => m.ruleId).join(",")}` : "") +
    (extra.length ? `  extra=${extra.map((f) => `${f.ruleId}@${f.slug}`).join(",")}` : "") +
    (report ? "" : `  (${run.outcome})`),
  );
  if (i < cases.length - 1 && delay > 0) await new Promise((r) => setTimeout(r, delay)); // stay under free-tier rate limits
}

const passed = rows.filter((r) => r.pass).length;
const avg = (k: string) => Math.round(rows.reduce((n, r) => n + (r[k] ?? 0), 0) / Math.max(1, rows.length));
const rankedRows = rows.filter((r) => r.ranked !== null);
const md = [
  `# Eval results`,
  ``,
  `- Run: ${runId} · model: \`${arg("model") ?? process.env.AUDITOR_MODEL ?? "google/gemini-2.5-flash"}\` · base: \`${basePath}\` · AI judge rules: ${ai ? "on" : "off"}`,
  `- **Passed ${passed}/${rows.length}** · fixes ranked correctly ${rankedRows.filter((r) => r.ranked).length}/${rankedRows.length} (info)`,
  `- Average per case: ${(avg("ms") / 1000).toFixed(1)} s · ${avg("steps")} model steps · ${avg("toolCalls")} tool calls · ${avg("tokensIn")} tokens in / ${avg("tokensOut")} out`,
  ``,
  `| Case | Result | Caught | No false alarm | Report | Fix ranked | Missed | Extra | Steps | Tools | s |`,
  `|---|---|---|---|---|---|---|---|---|---|---|`,
  ...rows.map((r) => `| ${r.id} | ${r.pass ? "✅ PASS" : "❌ FAIL"} | ${r.caught ? "✓" : "✗"} | ${r.noFalse ? "✓" : "✗"} | ${r.report ? "✓" : "✗"} | ${r.ranked === null ? "-" : r.ranked ? "✓" : "✗"} | ${r.missed.join(" ")} | ${r.extra.join(" ")} | ${r.steps} | ${r.toolCalls} | ${((r.ms ?? 0) / 1000).toFixed(1)} |`),
  ``,
  `Traces: \`${outDir}/<case>/trace.jsonl\``,
].join("\n");
writeFileSync(join(outDir, "results.md"), md + "\n");
writeFileSync(join(outDir, "results.json"), JSON.stringify(rows, null, 2));
if (!only) {
  mkdirSync("evals/results", { recursive: true });
  writeFileSync("evals/results/latest.md", md + "\n");
}
console.log(`\nPassed ${passed}/${rows.length}  ·  ${join(outDir, "results.md")}`);
process.exitCode = passed === rows.length ? 0 : 1;
