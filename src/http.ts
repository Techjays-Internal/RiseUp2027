// The auditor's HTTP API as one Node request handler, used by:
//   • src/server.ts            local / always-on hosts (npm run serve)
//   • Vercel function (api)     built by scripts/build-vercel.ts
//
//   GET  /health          → { ok, rules, model }
//   POST /audit           Authorization: Bearer <AUDITOR_SECRET>
//                         { snapshot, scope: "site" | "page", page?, aiRules?, rulesOnly?, model?, timeBudgetMs? } → AuditResult
//   POST /audit/summary   Authorization: Bearer <AUDITOR_SECRET>
//                         { snapshot (full site), pages: AuditResult[] (one per page), aiRules?, model? } → AuditResult (site)
//
// The auditor has NO database access: the portfolio app verifies the user, builds the snapshot and calls this.
import { timingSafeEqual } from "node:crypto";
import type { IncomingMessage, ServerResponse } from "node:http";
import { z } from "zod";
import { DEFAULT_MODEL } from "./agent.ts";
import { auditSnapshot } from "./audit.ts";
import { RULES } from "./rules/index.ts";
import { summarizeSite } from "./summary.ts";

const MAX_BODY = 10 * 1024 * 1024;
const MAX_QUEUE = 5; // per process; on serverless each instance has its own (the app's per-user rate limit applies)
const ON_SERVERLESS = !!process.env.VERCEL;
/** On serverless (≈60 s request limit on Vercel's free plan) stop the agent at ~50 s and return what it found. */
const SERVERLESS_BUDGET_MS = Number(process.env.AUDIT_TIME_BUDGET_MS ?? 50_000);

const model = z.string().regex(/^google\/gemini-[\w.-]+$/).optional(); // callers may only pick another Gemini model
const snapshotShape = z.object({ sections: z.array(z.any()), pages: z.array(z.any()) }).passthrough();

const auditBody = z.object({
  snapshot: snapshotShape,
  scope: z.enum(["site", "page"]),
  page: z.string().optional(),
  aiRules: z.boolean().optional(),
  rulesOnly: z.boolean().optional(),
  model,
  timeBudgetMs: z.number().int().min(5_000).max(290_000).optional(),
}).refine((b) => b.scope === "site" || !!b.page, { message: "page is required when scope is 'page'" });

const summaryBody = z.object({
  snapshot: snapshotShape,
  pages: z.array(z.object({ version: z.string(), pages: z.array(z.any()), findings: z.array(z.any()) }).passthrough()).max(200),
  aiRules: z.boolean().optional(),
  model,
});

function authorised(req: IncomingMessage): boolean {
  const secret = process.env.AUDITOR_SECRET ?? "";
  if (secret.length < 24) return false;
  const got = Buffer.from(String(req.headers.authorization ?? "").replace(/^Bearer\s+/i, ""));
  const want = Buffer.from(secret);
  return got.length === want.length && timingSafeEqual(got, want);
}

function send(res: ServerResponse, status: number, body: unknown) {
  res.statusCode = status;
  res.setHeader("content-type", "application/json");
  res.end(JSON.stringify(body));
}

async function readJson(req: IncomingMessage): Promise<unknown> {
  // Some hosts pre-parse the body.
  const pre = (req as unknown as { body?: unknown }).body;
  if (pre !== undefined && pre !== null && typeof pre !== "string" && !Buffer.isBuffer(pre)) return pre;
  let size = 0;
  const chunks: Buffer[] = [];
  for await (const c of req) {
    size += c.length;
    if (size > MAX_BODY) throw Object.assign(new Error("body too large"), { status: 413 });
    chunks.push(c as Buffer);
  }
  return JSON.parse(Buffer.concat(chunks).toString("utf8") || "{}");
}

// One-at-a-time queue (shared free-tier Gemini quota per process).
let running: Promise<unknown> = Promise.resolve();
let queued = 0;
function enqueue<T>(job: () => Promise<T>): Promise<T> {
  queued++;
  const p = running.then(job, job).finally(() => queued--);
  running = p.catch(() => {});
  return p;
}

export default async function handler(req: IncomingMessage, res: ServerResponse) {
  const path = (req.url ?? "/").split("?")[0].replace(/\/+$/, "") || "/";
  try {
    if (req.method === "GET" && (path === "/health" || path === "/api/health")) {
      return send(res, 200, { ok: true, rules: RULES.length, model: process.env.AUDITOR_MODEL ?? DEFAULT_MODEL, queued, serverless: ON_SERVERLESS });
    }
    const isAudit = path === "/audit" || path === "/api/audit";
    const isSummary = path === "/audit/summary" || path === "/api/audit/summary";
    if (req.method !== "POST" || (!isAudit && !isSummary)) return send(res, 404, { error: "not found" });
    if (!process.env.AUDITOR_SECRET || process.env.AUDITOR_SECRET.length < 24) return send(res, 500, { error: "auditor misconfigured: AUDITOR_SECRET missing" });
    if (!authorised(req)) return send(res, 401, { error: "unauthorised" });
    if (queued >= MAX_QUEUE) return send(res, 429, { error: "auditor busy, retry shortly" });
    const started = Date.now();

    if (isSummary) {
      const parsed = summaryBody.safeParse(await readJson(req));
      if (!parsed.success) return send(res, 400, { error: "invalid request", details: parsed.error.issues.map((i) => `${i.path.join(".")}: ${i.message}`) });
      const b = parsed.data;
      const result = await enqueue(() => summarizeSite({ snapshot: b.snapshot as any, pages: b.pages as any, aiRules: b.aiRules, model: b.model }));
      console.log(`${new Date().toISOString()} summary ${b.pages.length} pages → ${result.outcome} in ${Date.now() - started} ms`);
      return send(res, 200, result);
    }

    const parsed = auditBody.safeParse(await readJson(req));
    if (!parsed.success) return send(res, 400, { error: "invalid request", details: parsed.error.issues.map((i) => `${i.path.join(".")}: ${i.message}`) });
    const b = parsed.data;
    const timeBudgetMs = b.timeBudgetMs ?? (ON_SERVERLESS ? SERVERLESS_BUDGET_MS : undefined);
    const result = await enqueue(() =>
      auditSnapshot({ snapshot: b.snapshot as any, scope: b.scope, page: b.page, aiRules: b.aiRules, rulesOnly: b.rulesOnly, model: b.model, echo: false, source: "api", timeBudgetMs }),
    );
    console.log(`${new Date().toISOString()} audit ${b.scope}${b.page ? `:${b.page}` : ""} → ${result.outcome} in ${Date.now() - started} ms (rules ${result.scores.rules})`);
    return send(res, 200, result);
  } catch (err: any) {
    const status = err?.status ?? (err instanceof SyntaxError ? 400 : 500);
    return send(res, status, { error: status === 500 ? "audit failed" : err.message, detail: status === 500 ? String(err?.message ?? err).slice(0, 300) : undefined });
  }
}
