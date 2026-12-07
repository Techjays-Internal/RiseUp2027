// report.md, rendered from an AuditResult (src/result.ts), so the markdown, the API response and any UI
// always show the same numbers. Passing checks are listed in green (✅).
import type { AuditResult, Check } from "./result.ts";
import type { Finding } from "./types.ts";

const PENALTY = { error: 10, warning: 3, info: 0.5 } as const;

export function rulesScore(findings: Pick<Finding, "severity">[]): number {
  return Math.max(0, Math.round(100 - findings.reduce((n, f) => n + PENALTY[f.severity], 0)));
}

const ICON = { error: "❌", warning: "⚠️", info: "💡" } as const;
const CHECK_ICON: Record<Check["status"], string> = { pass: "✅", fail: "❌", warn: "⚠️", tip: "💡", "n/a": "·" };
const CAT_ORDER = ["media", "text", "cliche", "speed", "structure", "trust", "accessibility"];
const fmtSec = (s: number) => (s >= 60 ? `${Math.floor(s / 60)}m${String(s % 60).padStart(2, "0")}s` : `${s}s`);
const cell = (s: string) => s.replace(/\|/g, "/").replace(/\n/g, " ");

function checkLine(checks: Check[]) {
  const by = (s: Check["status"]) => checks.filter((c) => c.status === s);
  const pass = by("pass"), bad = [...by("fail"), ...by("warn")], tips = by("tip"), na = by("n/a");
  const lines = [`✅ **${pass.length} passing**: ${pass.map((c) => c.name).join(" · ") || "-"}`];
  if (bad.length) lines.push(`❌⚠️ **${bad.length} failing**: ${bad.map((c) => `${CHECK_ICON[c.status]} ${c.name}`).join(" · ")}`);
  if (tips.length) lines.push(`💡 **${tips.length} with tips**: ${tips.map((c) => c.name).join(" · ")}`);
  if (na.length) lines.push(`<sub>not applicable / not run: ${na.length}</sub>`);
  return lines.map((l) => `- ${l}`);
}

export function renderReport(r: AuditResult) {
  const L: string[] = [];
  const u = r.usage;
  L.push(`# Portfolio audit`, ``);
  L.push(`- Scope: ${r.input.scope === "page" ? `page "${r.input.page}"` : "whole portfolio"} · ${r.pages.length} page(s) audited · ${r.input.rulesActive} rules active (${r.input.aiRules ? "incl. AI judge" : "AI judge off"})`);
  L.push(`- Model: \`${r.input.model}\` · ${(u.ms / 1000).toFixed(1)} s · ${u.agentSteps} agent steps, ${u.judgeCalls} judge calls, ${u.toolCalls} tool calls · tokens in ${u.tokensIn}, out ${u.tokensOut} · **cost ${u.costUsd !== undefined ? `$${u.costUsd.toFixed(5)}` : "-"}** (paid-tier equivalent) · outcome: ${r.outcome}`);
  const guards = Object.entries(u.guards ?? {});
  if (guards.length || u.toolErrors) L.push(`- Harness: ${u.toolErrors ?? 0} tool errors handled${guards.length ? ` · guards fired: ${guards.map(([k, v]) => `${k}×${v}`).join(", ")}` : ""}`);
  L.push(`- **Rules ${r.scores.rules}/100** · **Reading & experience ${r.scores.experience}/100** · **Client ${r.scores.client ?? "-"}/10**`);
  L.push(`- ✅ ${r.counts.passed} checks passing · ❌/⚠️ ${r.counts.failedChecks} checks failing · ${r.counts.errors} errors, ${r.counts.warnings} warnings, ${r.counts.tips} tips`, ``);

  if (r.summary) {
    L.push(`> ${r.summary.headline}`, ``, `## Top fixes`);
    r.summary.topFixes.forEach((f, i) => L.push(`${i + 1}. **${f.slug}**: ${f.fix}${f.ruleIds.length ? ` (${f.ruleIds.join(", ")})` : ""}. _${f.why}_`));
    L.push(``, `**Strongest:** ${r.summary.strongest.join(", ") || "-"} · **Weakest links:** ${r.summary.weakest.join(", ") || "-"}`, ``);
  } else {
    L.push(`> No judgement section (${r.outcome}). Findings and checks below are complete for the pages checked.`, ``);
  }

  L.push(`## Pages`, `| Page | Rules | Experience | Client | ✅ passing | Verdict | Client's view |`, `|---|---|---|---|---|---|---|`);
  for (const p of [...r.pages].sort((a, b) => a.scores.rules - b.scores.rules)) {
    const applicable = p.checks.filter((c) => c.status !== "n/a");
    L.push(`| ${p.url ? `[${p.slug}](${p.url})` : p.slug} | ${p.scores.rules} | ${p.scores.experience} | ${p.scores.client ?? "-"} | ${applicable.filter((c) => c.status === "pass").length}/${applicable.length} | ${p.verdict ?? "-"} | ${cell(p.clientView ?? "")} |`);
  }

  L.push(``, `## Page statistics`);
  L.push(`| Page | Words | Read | Browse | Watch all | Flesch | Avg sent. | Long sent. | Passive | Clichés /100w | Photos | Videos | Embeds | Video min | Titled | Frames (variety) | Weight MB | Days since update |`);
  L.push(`|---|${"---|".repeat(17)}`);
  for (const p of r.pages) {
    const m = p.metrics as any;
    const frames = Object.entries(m.ratioMix ?? {}).map(([k, v]) => `${k}×${v}`).join(" ") || "-";
    L.push(`| ${p.slug} | ${m.words} | ${fmtSec(m.readSeconds)} | ${fmtSec(m.browseSeconds)} | ${fmtSec(m.watchAllSeconds)} | ${m.flesch ?? "-"} | ${m.avgSentenceWords} | ${m.longSentencePct}% | ${m.passivePct}% | ${m.clichePer100Words} | ${m.photos} | ${m.videos} | ${m.embeds} | ${m.videoMinutes} | ${m.titleCoveragePct}% | ${frames} (${m.ratioVariety}) | ${m.pageWeightMB ?? "-"} | ${m.daysSinceUpdate ?? "-"} |`);
  }

  L.push(``, `## Checks and findings`, ``, `### Whole site`, ...checkLine(r.site.checks));
  const siteFs = r.findings.filter((f) => !r.pages.some((p) => p.slug === f.slug));
  L.push(...findingLines(siteFs));
  for (const p of r.pages) {
    L.push(``, `### ${p.slug}`, ...checkLine(p.checks));
    L.push(...findingLines(r.findings.filter((f) => f.slug === p.slug)));
  }

  L.push(``, `## Rules used`);
  const all = [...r.site.checks, ...(r.pages[0]?.checks ?? [])];
  for (const c of CAT_ORDER) {
    const rs = all.filter((x) => x.category === c);
    if (rs.length) L.push(`- **${c}**: ${rs.map((x) => `\`${x.ruleId}\`${x.kind === "ai" ? " (AI)" : ""}`).join(", ")}`);
  }
  return L.join("\n") + "\n";
}

function findingLines(fs: AuditResult["findings"]): string[] {
  const out: string[] = [];
  const sorted = [...fs].sort((a, b) => CAT_ORDER.indexOf(a.category) - CAT_ORDER.indexOf(b.category) || "ewi".indexOf(a.severity[0]) - "ewi".indexOf(b.severity[0]));
  let cat = "";
  for (const f of sorted) {
    if (f.category !== cat) out.push(``, `**${(cat = f.category)}**`);
    const target = f.target.length > 90 ? f.target.slice(0, 87) + "…" : f.target;
    out.push(`- ${ICON[f.severity]} \`${f.ruleId}\`${f.source === "ai" ? " (AI)" : ""} ${target}: ${f.message}${f.suggestion ? `  \n  → _${f.suggestion.replace(/\s*\n+\s*/g, " / ")}_` : ""}`);
  }
  return out;
}
