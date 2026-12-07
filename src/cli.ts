// npm run audit -- [--data data/snapshot.json] [--page <slug>] [--model google/gemini-2.5-flash] [--no-ai] [--rules-only]
//                  [--max-cost 0.05] [--chaos measure_media:throw[:times]]  (chaos modes: throw | timeout | garbage | empty)
//   --rules-only: no LLM at all. Runs every code rule + real file measurement directly (instant, free,
//   deterministic). Useful as a fallback when the model is rate-limited.
import "dotenv/config";
import { writeFileSync } from "node:fs";
import { join } from "node:path";
import { auditSnapshot } from "./audit.ts";
import { loadSnapshot } from "./data.ts";
import { renderReport } from "./report.ts";
import { fmtUsd } from "./cost.ts";

const arg = (n: string) => {
  const i = process.argv.indexOf(`--${n}`);
  return i > -1 ? process.argv[i + 1] : undefined;
};
const flag = (n: string) => process.argv.includes(`--${n}`);

if (!process.env.GOOGLE_API_KEY && !flag("rules-only")) {
  console.error("GOOGLE_API_KEY is not set. Copy .env.example to .env and add your Gemini key.");
  process.exit(1);
}

const dataPath = arg("data") ?? "data/snapshot.json";
const page = arg("page");
const dir = join("runs", new Date().toISOString().replace(/[:.]/g, "-"));

const chaos = process.argv.flatMap((a, i) => (a === "--chaos" ? [process.argv[i + 1]] : [])).map((spec) => {
  const [tool, mode, times] = spec.split(":");
  return { tool, mode: mode as "throw" | "timeout" | "garbage" | "empty", times: times ? Number(times) : undefined };
});
const result = await auditSnapshot({
  snapshot: loadSnapshot(dataPath), scope: page ? "page" : "site", page, model: arg("model"),
  aiRules: !flag("no-ai"), rulesOnly: flag("rules-only"), traceDir: dir, source: dataPath,
  maxCostUsd: arg("max-cost") ? Number(arg("max-cost")) : undefined, chaos: chaos.length ? chaos : undefined,
});
writeFileSync(join(dir, "report.md"), renderReport(result));
writeFileSync(join(dir, "report.json"), JSON.stringify(result, null, 2));

const s = result.scores, c = result.counts;
console.log(`\nRules ${s.rules}/100 · Reading & experience ${s.experience}/100 · Client ${s.client ?? "-"}/10`);
console.log(`✅ ${c.passed} checks passing · ❌/⚠️ ${c.failedChecks} failing · ${c.errors} errors, ${c.warnings} warnings, ${c.tips} tips`);
const u = result.usage;
const g = Object.entries(u.guards ?? {}).map(([k, v]) => `${k}×${v}`).join(" ");
console.log(`Cost ${fmtUsd(u.costUsd ?? 0)} (paid-tier equivalent) · ${(u.ms / 1000).toFixed(1)} s · ${u.toolErrors ?? 0} tool errors${g ? ` · guards: ${g}` : ""}`);
if (result.summary) {
  console.log(`“${result.summary.headline}”`);
  result.summary.topFixes.forEach((f, i) => console.log(`  ${i + 1}. [${f.slug}] ${f.fix}`));
}
console.log(`\nReport: ${join(dir, "report.md")}  (AuditResult v${result.version}: report.json)\nTrace:  ${join(dir, "trace.jsonl")}`);
if (!result.outcome.startsWith("ok")) process.exitCode = 1;
