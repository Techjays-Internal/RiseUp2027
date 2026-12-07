// Step-by-step trace of a run: every model call (tokens, latency, cost), every tool call (args, latency, result) and
// every harness decision (loop blocked, budget hit, tool timeout/retry, injected fault). Written as JSONL to
// runs/<id>/trace.jsonl and summarised on the console.
import { appendFileSync, mkdirSync } from "node:fs";
import { join } from "node:path";
import { costUsd, fmtUsd } from "./cost.ts";

export type GuardKind = "loop" | "budget" | "timeout" | "tool_error" | "chaos" | "retry" | "invalid_output";

export type TraceEvent =
  | { type: "run_start"; t: number; model: string; input: string; data: string; maxCostUsd?: number }
  | { type: "model"; t: number; step: number; ms: number; finishReason?: string; inputTokens?: number; outputTokens?: number; costUsd: number; toolCalls: string[]; text?: string }
  | { type: "tool"; t: number; step: number; name: string; args: unknown; ms: number; ok: boolean; result: string }
  | { type: "guard"; t: number; step: number; kind: GuardKind; tool?: string; detail: string }
  | {
      type: "run_end"; t: number; ms: number; steps: number; judgeCalls: number; inputTokens: number; outputTokens: number;
      costUsd: number; toolCalls: number; toolErrors: number; guards: Partial<Record<GuardKind, number>>; outcome: string;
    };

const short = (v: unknown, n = 160) => {
  const s = typeof v === "string" ? v : JSON.stringify(v);
  return s && s.length > n ? s.slice(0, n) + "…" : s;
};
const isErrorResult = (v: unknown) => !!v && typeof v === "object" && "error" in (v as object) && (v as { ok?: boolean }).ok !== true;

export class Tracer {
  readonly events: TraceEvent[] = [];
  readonly file: string | null;
  private step = 1;
  private lastMark = performance.now();
  private firstToolStart: number | null = null; // tools can run in parallel, so use their wall-clock span
  private lastToolEnd: number | null = null;
  private readonly started = performance.now();
  private model = "google/gemini-2.5-flash";
  /** Running equivalent-paid cost of the run so far (agent steps + AI-judge calls). */
  costUsd = 0;
  /** Called after every model call with the running cost (the budget guard listens here). */
  onCost?: (totalUsd: number) => void;

  constructor(dir: string | null, private readonly echo = true) {
    if (dir) mkdirSync(dir, { recursive: true });
    this.file = dir ? join(dir, "trace.jsonl") : null;
  }

  private push(e: TraceEvent) {
    this.events.push(e);
    if (this.file) appendFileSync(this.file, JSON.stringify(e) + "\n");
  }

  private now() {
    return Math.round(performance.now() - this.started);
  }

  private addCost(input?: number, output?: number) {
    const c = costUsd(this.model, input ?? 0, output ?? 0);
    this.costUsd += c;
    this.onCost?.(this.costUsd);
    return c;
  }

  start(model: string, input: string, data: string, maxCostUsd?: number) {
    this.model = model;
    this.push({ type: "run_start", t: this.now(), model, input, data, maxCostUsd });
    if (this.echo) console.log(`\n▶ run  model=${model}  data=${data}${maxCostUsd ? `  budget=${fmtUsd(maxCostUsd)}` : ""}\n  input: ${short(input, 200)}`);
  }

  /** Wrap a tool body so its timing, args and result land in the trace. A returned `{ error }` counts as a failure. */
  async tool<T>(name: string, args: unknown, fn: () => Promise<T> | T): Promise<T> {
    const t0 = performance.now();
    this.firstToolStart ??= t0;
    try {
      const res = await fn();
      const ms = Math.round(performance.now() - t0);
      this.lastToolEnd = Math.max(this.lastToolEnd ?? 0, performance.now());
      const ok = !isErrorResult(res);
      this.push({ type: "tool", t: this.now(), step: this.step, name, args, ms, ok, result: short(res, 300) });
      if (this.echo) console.log(`    ↳ tool ${name}(${short(args, 80)})  ${ms}ms  ${ok ? "→" : "✗"} ${short(res, 110)}`);
      return res;
    } catch (err: any) {
      const ms = Math.round(performance.now() - t0);
      this.lastToolEnd = Math.max(this.lastToolEnd ?? 0, performance.now());
      this.push({ type: "tool", t: this.now(), step: this.step, name, args, ms, ok: false, result: String(err?.message ?? err) });
      if (this.echo) console.log(`    ↳ tool ${name}(${short(args, 80)})  ${ms}ms  ✗ ${err?.message ?? err}`);
      throw err;
    }
  }

  /** A harness decision: blocked loop, budget stop, timeout, retry, injected fault, invalid tool output. */
  guard(kind: GuardKind, detail: string, tool?: string) {
    this.push({ type: "guard", t: this.now(), step: this.step, kind, tool, detail });
    if (this.echo) console.log(`    ⛨ guard ${kind}${tool ? ` [${tool}]` : ""}: ${short(detail, 140)}`);
  }

  /** Called after each model step (model call + the tools it requested). */
  modelStep(s: { finishReason?: string; usage?: any; toolCalls?: any[]; text?: string }) {
    const now = performance.now();
    // Model time = step wall time minus the wall-clock span during which tools were running.
    const toolSpan = this.firstToolStart !== null && this.lastToolEnd !== null ? this.lastToolEnd - this.firstToolStart : 0;
    const ms = Math.max(0, Math.round(now - this.lastMark - toolSpan));
    const toolCalls = (s.toolCalls ?? []).map((c: any) => c?.payload?.toolName ?? c?.toolName ?? "?");
    const inputTokens = s.usage?.inputTokens ?? s.usage?.promptTokens;
    const outputTokens = s.usage?.outputTokens ?? s.usage?.completionTokens;
    const cost = this.addCost(inputTokens, outputTokens);
    this.push({ type: "model", t: this.now(), step: this.step, ms, finishReason: s.finishReason, inputTokens, outputTokens, costUsd: cost, toolCalls, text: s.text ? short(s.text, 300) : undefined });
    if (this.echo) console.log(`  ● step ${this.step}  model ${ms}ms  tokens in=${inputTokens ?? "?"} out=${outputTokens ?? "?"}  ${fmtUsd(cost)} (run ${fmtUsd(this.costUsd)})  → ${toolCalls.length ? toolCalls.join(", ") : s.finishReason}`);
    this.step++;
    this.lastMark = now;
    this.firstToolStart = null;
    this.lastToolEnd = null;
  }

  /** A model call made inside a tool (the AI judge). Counted in the run's token and cost totals. */
  subModel(label: string, ms: number, usage: any) {
    const inputTokens = usage?.inputTokens ?? usage?.promptTokens;
    const outputTokens = usage?.outputTokens ?? usage?.completionTokens;
    const cost = this.addCost(inputTokens, outputTokens);
    this.push({ type: "model", t: this.now(), step: this.step, ms, inputTokens, outputTokens, costUsd: cost, toolCalls: [], text: label });
    if (this.echo) console.log(`      ◆ ${label}  model ${ms}ms  tokens in=${inputTokens ?? "?"} out=${outputTokens ?? "?"}  ${fmtUsd(cost)}`);
  }

  end(outcome: string) {
    const models = this.events.filter((e) => e.type === "model") as Extract<TraceEvent, { type: "model" }>[];
    const agentSteps = models.filter((m) => !m.text?.startsWith("judge:")).length;
    const tools = this.events.filter((e) => e.type === "tool") as Extract<TraceEvent, { type: "tool" }>[];
    const guards: Partial<Record<GuardKind, number>> = {};
    for (const g of this.events) if (g.type === "guard") guards[g.kind] = (guards[g.kind] ?? 0) + 1;
    const e: TraceEvent = {
      type: "run_end", t: this.now(), ms: this.now(), steps: agentSteps, judgeCalls: models.length - agentSteps,
      inputTokens: models.reduce((n, m) => n + (m.inputTokens ?? 0), 0),
      outputTokens: models.reduce((n, m) => n + (m.outputTokens ?? 0), 0),
      costUsd: Math.round(this.costUsd * 1e6) / 1e6,
      toolCalls: tools.length, toolErrors: tools.filter((t) => !t.ok).length, guards, outcome,
    };
    this.push(e);
    if (this.echo) {
      const g = Object.entries(guards).map(([k, v]) => `${k}×${v}`).join(" ");
      console.log(`■ end  ${outcome}  ${e.steps} agent steps, ${e.judgeCalls} judge calls, ${e.toolCalls} tool calls (${e.toolErrors} failed), tokens in=${e.inputTokens} out=${e.outputTokens}, ${fmtUsd(e.costUsd)}, ${(e.ms / 1000).toFixed(1)}s${g ? `  guards: ${g}` : ""}`);
    }
    return e;
  }
}
