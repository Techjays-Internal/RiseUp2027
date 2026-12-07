// One entry point for "audit this snapshot": used by the CLI and the HTTP server.
import { runAudit } from "./agent.ts";
import { buildResult, type AuditResult } from "./result.ts";
import { rulesOnly } from "./rules-only.ts";
import type { Snapshot } from "./types.ts";
import type { Chaos } from "./harness.ts";

export interface AuditRequest {
  snapshot: Snapshot;
  scope: "site" | "page";
  page?: string;
  model?: string;
  aiRules?: boolean; // default true
  rulesOnly?: boolean; // no LLM at all
  traceDir?: string | null;
  echo?: boolean;
  source?: string;
  /** Cap for the agent run (ms), e.g. ~50 s on serverless hosts with a 60 s limit. */
  timeBudgetMs?: number;
  /** Per-run cost cap (US$). */
  maxCostUsd?: number;
  /** Deliberate tool faults (CLI/evals only). */
  chaos?: Chaos[];
}

export async function auditSnapshot(req: AuditRequest): Promise<AuditResult> {
  const runId = new Date().toISOString().replace(/[:.]/g, "-") + "-" + Math.random().toString(36).slice(2, 6);
  const page = req.scope === "page" ? req.page : undefined;
  if (req.scope === "page" && !req.snapshot.pages.some((p) => p.slug === page)) throw new Error(`page "${page}" is not in the snapshot`);
  const run = req.rulesOnly
    ? await rulesOnly(req.snapshot, page, req.traceDir ?? null, req.echo ?? true)
    : await runAudit({ snap: req.snapshot, dataLabel: req.source ?? "api", page, model: req.model, traceDir: req.traceDir ?? null, echo: req.echo ?? true, aiRules: req.aiRules ?? true, timeBudgetMs: req.timeBudgetMs, maxCostUsd: req.maxCostUsd, chaos: req.chaos });
  const end = run.summary.type === "run_end" ? run.summary : null;
  return buildResult(req.snapshot, run.state, {
    runId, outcome: run.outcome, scope: req.scope, page, model: run.model, aiRules: run.aiRules, source: req.source,
    usage: {
      ms: end?.ms ?? 0, agentSteps: end?.steps ?? 0, judgeCalls: end?.judgeCalls ?? 0, toolCalls: end?.toolCalls ?? 0,
      tokensIn: end?.inputTokens ?? 0, tokensOut: end?.outputTokens ?? 0,
      costUsd: end?.costUsd ?? 0, toolErrors: end?.toolErrors ?? 0, guards: end?.guards ?? {},
    },
  });
}
