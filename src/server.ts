// HTTP API for the auditor ("the brain"). It has NO database access: the portfolio app (the front door)
// verifies the user's Firebase token, builds that user's snapshot, and calls this service.
//
//   POST /audit     Authorization: Bearer <AUDITOR_SECRET>
//                   { snapshot, scope: "site" | "page", page?, aiRules?, rulesOnly?, model? }  →  AuditResult
//   GET  /health    → { ok, rules, model }
//
// npm run serve   (needs GOOGLE_API_KEY and AUDITOR_SECRET in .env; PORT defaults to 8787)
import "dotenv/config";
import { timingSafeEqual } from "node:crypto";
import { createServer, type IncomingMessage, type ServerResponse } from "node:http";
import { z } from "zod";
import { DEFAULT_MODEL } from "./agent.ts";
import { auditSnapshot } from "./audit.ts";
import { RULES } from "./rules/index.ts";

const PORT = Number(process.env.PORT ?? 8787);
const SECRET = process.env.AUDITOR_SECRET ?? "";
const MAX_BODY = 10 * 1024 * 1024;
const MAX_QUEUE = 5; // audits share one free-tier Gemini quota; run one at a time
if (SECRET.length < 24) {
  console.error("AUDITOR_SECRET must be set (≥ 24 chars) in .env; the portfolio app sends it as a Bearer token.");
  process.exit(1);
}

const bodySchema = z.object({
  snapshot: z.object({ sections: z.array(z.any()), pages: z.array(z.any()) }).passthrough(),
  scope: z.enum(["site", "page"]),
  page: z.string().optional(),
  aiRules: z.boolean().optional(),
  rulesOnly: z.boolean().optional(),
  model: z.string().regex(/^google\/gemini-[\w.-]+$/).optional(), // callers may only pick another Gemini model
}).refine((b) => b.scope === "site" || !!b.page, { message: "page is required when scope is 'page'" });

function authorised(req: IncomingMessage): boolean {
  const got = Buffer.from((req.headers.authorization ?? "").replace(/^Bearer\s+/i, ""));
  const want = Buffer.from(SECRET);
  return got.length === want.length && timingSafeEqual(got, want);
}

function send(res: ServerResponse, status: number, body: unknown) {
  res.writeHead(status, { "content-type": "application/json" });
  res.end(JSON.stringify(body));
}

async function readJson(req: IncomingMessage): Promise<unknown> {
  let size = 0;
  const chunks: Buffer[] = [];
  for await (const c of req) {
    size += c.length;
    if (size > MAX_BODY) throw Object.assign(new Error("body too large"), { status: 413 });
    chunks.push(c);
  }
  return JSON.parse(Buffer.concat(chunks).toString("utf8"));
}

// Simple one-at-a-time queue.
let running: Promise<unknown> = Promise.resolve();
let queued = 0;
function enqueue<T>(job: () => Promise<T>): Promise<T> {
  queued++;
  const p = running.then(job, job).finally(() => queued--);
  running = p.catch(() => {});
  return p;
}

createServer(async (req, res) => {
  try {
    if (req.method === "GET" && req.url === "/health") return send(res, 200, { ok: true, rules: RULES.length, model: process.env.AUDITOR_MODEL ?? DEFAULT_MODEL, queued });
    if (req.method !== "POST" || req.url !== "/audit") return send(res, 404, { error: "not found" });
    if (!authorised(req)) return send(res, 401, { error: "unauthorised" });
    if (queued >= MAX_QUEUE) return send(res, 429, { error: "auditor busy, retry shortly" });

    const parsed = bodySchema.safeParse(await readJson(req));
    if (!parsed.success) return send(res, 400, { error: "invalid request", details: parsed.error.issues.map((i) => `${i.path.join(".")}: ${i.message}`) });
    const b = parsed.data;
    const started = Date.now();
    const result = await enqueue(() =>
      auditSnapshot({ snapshot: b.snapshot as any, scope: b.scope, page: b.page, aiRules: b.aiRules, rulesOnly: b.rulesOnly, model: b.model, echo: false, source: "api" }),
    );
    console.log(`${new Date().toISOString()} audit ${b.scope}${b.page ? `:${b.page}` : ""} → ${result.outcome} in ${Date.now() - started} ms (rules ${result.scores.rules})`);
    return send(res, 200, result);
  } catch (err: any) {
    const status = err?.status ?? (err instanceof SyntaxError ? 400 : 500);
    return send(res, status, { error: status === 500 ? "audit failed" : err.message, detail: status === 500 ? String(err?.message ?? err).slice(0, 300) : undefined });
  }
}).listen(PORT, () => console.log(`portfolio-auditor API on :${PORT} · ${RULES.length} rules · POST /audit`));
