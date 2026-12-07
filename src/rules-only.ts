// The same tools the agent uses, called directly in a fixed order with no LLM: list → check → measure for
// every visible page. No judgement section. Deterministic, free, and works when the model is unavailable.
import { visiblePages } from "./data.ts";
import { Tracer } from "./trace.ts";
import { createTools, newRunState } from "./tools.ts";
import { Harness } from "./harness.ts";
import type { Snapshot } from "./types.ts";

export async function rulesOnly(snap: Snapshot, page: string | undefined, traceDir: string | null, echo = true) {
  const tracer = new Tracer(traceDir, echo);
  const state = newRunState();
  const tools = createTools(snap, state, tracer, { model: "none", aiRules: false, harness: new Harness(tracer, { maxCostUsd: Infinity }) });
  const slugs = page ? [page] : visiblePages(snap).map((p) => p.slug);
  tracer.start("none (rules only)", page ? `rules-only: ${page}` : "rules-only: whole portfolio", "");
  const ctx = {} as any;
  await tools.list_pages.execute({}, ctx);
  for (const slug of slugs) {
    await tools.check_rules.execute({ slug }, ctx);
    await tools.measure_media.execute({ slug }, ctx);
  }
  const summary = tracer.end("ok (rules only, no judgement)");
  return { model: "none (rules only)", state, text: "", trace: tracer.events, summary, outcome: "ok (rules only)", maxSteps: 0, aiRules: false };
}
