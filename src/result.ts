// AuditResult: the one versioned output format. The CLI writes it as report.json, the HTTP API returns it,
// and a UI can render everything from it (scores, page stats, passing checks in green, findings, reviews).
import { createHash } from "node:crypto";
import { z } from "zod";
import { findPage, pageUrl, sectionFor, visiblePages } from "./data.ts";
import { experienceScore, mediaRefs, pageMetrics } from "./metrics.ts";
import { rulesScore } from "./report.ts";
import { RULES } from "./rules/index.ts";
import type { RunState } from "./tools.ts";
import type { Finding, Snapshot } from "./types.ts";

export const RESULT_VERSION = "1.1"; // 1.1: findings carry `media` (exact photo/video)

export const checkStatus = z.enum(["pass", "fail", "warn", "tip", "n/a"]);
const check = z.object({
  ruleId: z.string(), name: z.string(), category: z.string(), kind: z.enum(["code", "ai"]), status: checkStatus,
  description: z.string().optional().describe("One line: what the rule checks (for tooltips)"),
});
const finding = z.object({
  id: z.string().describe("Stable id (same rule + page + target → same id across runs), for marking fixed/ignored in a UI"),
  ruleId: z.string(), category: z.string(), source: z.enum(["code", "ai"]), severity: z.enum(["error", "warning", "info"]),
  slug: z.string(), target: z.string(), message: z.string(), suggestion: z.string().optional(),
  media: z.object({
    url: z.string(), kind: z.enum(["image", "video", "youtube", "instagram"]), title: z.string().nullable(),
    poster: z.string().nullable(), blockId: z.string(), index: z.number(),
  }).optional().describe("Photo/video findings: the exact item (for thumbnails and deep links)"),
});

export const auditResultSchema = z.object({
  version: z.string(),
  runId: z.string(),
  createdAt: z.string(),
  outcome: z.string(),
  input: z.object({ scope: z.enum(["site", "page"]), page: z.string().nullable(), model: z.string(), aiRules: z.boolean(), rulesActive: z.number(), source: z.string().nullable() }),
  scores: z.object({ rules: z.number(), experience: z.number(), client: z.number().nullable() }),
  counts: z.object({ errors: z.number(), warnings: z.number(), tips: z.number(), passed: z.number(), failedChecks: z.number() }),
  summary: z.object({
    headline: z.string(), strongest: z.array(z.string()), weakest: z.array(z.string()),
    topFixes: z.array(z.object({ slug: z.string(), fix: z.string(), why: z.string(), ruleIds: z.array(z.string()) })),
  }).nullable(),
  pages: z.array(z.object({
    slug: z.string(), label: z.string(), url: z.string().nullable(),
    scores: z.object({ rules: z.number(), experience: z.number(), client: z.number().nullable() }),
    verdict: z.enum(["strong", "ok", "weak"]).nullable(), clientView: z.string().nullable(),
    metrics: z.record(z.string(), z.unknown()),
    checks: z.array(check),
  })),
  site: z.object({ checks: z.array(check) }),
  findings: z.array(finding),
  usage: z.object({
    ms: z.number(), agentSteps: z.number(), judgeCalls: z.number(), toolCalls: z.number(), tokensIn: z.number(), tokensOut: z.number(),
    costUsd: z.number().optional().describe("Equivalent paid-tier cost of the run (US$)"),
    toolErrors: z.number().optional(),
    guards: z.record(z.string(), z.number()).optional().describe("Harness decisions: loop, budget, timeout, retry, tool_error, invalid_output, chaos"),
  }),
});
export type AuditResult = z.infer<typeof auditResultSchema>;
export type Check = z.infer<typeof check>;

export const findingId = (f: Finding) => createHash("sha1").update(`${f.ruleId}|${f.slug}|${f.target}`).digest("hex").slice(0, 12);

function statusFrom(fs: Finding[]): Check["status"] {
  if (fs.some((f) => f.severity === "error")) return "fail";
  if (fs.some((f) => f.severity === "warning")) return "warn";
  if (fs.length) return "tip";
  return "pass";
}

/** Did this rule actually get evaluated on this page, and is it relevant to its content? */
function applicable(rule: (typeof RULES)[number], snap: Snapshot, slug: string, state: RunState): boolean {
  const page = findPage(snap, slug)!;
  if (rule.kind === "ai") return state.judgedPages.has(slug);
  if ((rule as any).needsNetwork && !state.measuredPages.has(slug)) return false;
  if (!(rule as any).needsNetwork && !state.checkedPages.has(slug)) return false;
  const refs = mediaRefs(page);
  if (rule.scope === "media" && refs.length === 0) return false;
  if (/video/.test(rule.id) && !refs.some((r) => r.kind === "video" && r.uploaded)) return false;
  if (/image|low-res|portrait|orientation/.test(rule.id) && !refs.some((r) => r.kind === "image")) return false;
  if (rule.id === "trust.brand-logo" && !page.brands?.length) return false;
  return true;
}

export function pageChecks(snap: Snapshot, slug: string, state: RunState): Check[] {
  return RULES.filter((r) => r.scope !== "site").map((r) => ({
    ruleId: r.id, name: r.name, category: r.category, kind: r.kind, description: r.description,
    status: applicable(r, snap, slug, state) ? statusFrom(state.findings.filter((f) => f.ruleId === r.id && f.slug === slug)) : "n/a",
  }));
}

export function siteChecks(state: RunState, judgedSite: boolean): Check[] {
  return RULES.filter((r) => r.scope === "site").map((r) => ({
    ruleId: r.id, name: r.name, category: r.category, kind: r.kind, description: r.description,
    status: r.kind === "ai" && !judgedSite ? "n/a" : statusFrom(state.findings.filter((f) => f.ruleId === r.id)),
  }));
}

export function buildResult(
  snap: Snapshot, state: RunState,
  meta: { runId: string; outcome: string; scope: "site" | "page"; page?: string; model: string; aiRules: boolean; source?: string; usage: AuditResult["usage"] },
): AuditResult {
  const audited = [...new Set([...state.checkedPages, ...state.measuredPages])].filter((s) => findPage(snap, s));
  const judgedSite = state.findings.some((f) => f.source === "ai" && f.slug === "(site)") || state.judgedSite === true;
  const pages = audited.map((slug) => {
    const page = findPage(snap, slug)!;
    const m = pageMetrics(page, snap);
    const j = state.report?.pages.find((p) => p.slug === slug);
    return {
      slug, label: sectionFor(snap, slug)?.label ?? slug, url: pageUrl(snap, slug),
      scores: { rules: rulesScore(state.findings.filter((f) => f.slug === slug)), experience: experienceScore(m), client: j?.clientScore ?? null },
      verdict: j?.verdict ?? null, clientView: j?.clientView ?? null,
      metrics: m as unknown as Record<string, unknown>,
      checks: pageChecks(snap, slug, state),
    };
  });
  const site = { checks: snap.partial ? siteChecks(state, false).map((c) => ({ ...c, status: "n/a" as const })) : siteChecks(state, judgedSite) };
  const allChecks = [...pages.flatMap((p) => p.checks), ...site.checks];
  const siteFindings = state.findings.filter((f) => !audited.includes(f.slug));
  const avg = (xs: number[]) => (xs.length ? Math.round(xs.reduce((a, b) => a + b, 0) / xs.length) : 0);
  const clients = pages.map((p) => p.scores.client).filter((c): c is number => c !== null);
  const sev = (s: Finding["severity"]) => state.findings.filter((f) => f.severity === s).length;
  return {
    version: RESULT_VERSION,
    runId: meta.runId,
    createdAt: new Date().toISOString(),
    outcome: meta.outcome,
    input: { scope: meta.scope, page: meta.page ?? null, model: meta.model, aiRules: meta.aiRules, rulesActive: RULES.length, source: meta.source ?? snap.source ?? null },
    scores: {
      rules: Math.max(0, avg(pages.map((p) => p.scores.rules)) - Math.round(siteFindings.reduce((n, f) => n + ({ error: 5, warning: 1.5, info: 0.25 })[f.severity], 0))),
      experience: avg(pages.map((p) => p.scores.experience)),
      client: clients.length ? Math.round((clients.reduce((a, b) => a + b, 0) / clients.length) * 10) / 10 : null,
    },
    counts: {
      errors: sev("error"), warnings: sev("warning"), tips: sev("info"),
      passed: allChecks.filter((c) => c.status === "pass").length,
      failedChecks: allChecks.filter((c) => c.status === "fail" || c.status === "warn").length,
    },
    summary: state.report ? { headline: state.report.headline, strongest: state.report.strongest, weakest: state.report.weakest, topFixes: state.report.topFixes } : null,
    pages,
    site,
    findings: state.findings.map((f) => ({ id: findingId(f), ...f })),
    usage: meta.usage,
  };
}

export { visiblePages };
