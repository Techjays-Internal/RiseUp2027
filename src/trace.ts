// Step-by-step trace of a run: every model call and tool call, with tokens and latency.
// Written as JSONL (one event per line) to runs/<id>/trace.jsonl and summarised on the console.
import { appendFileSync, mkdirSync } from "node:fs";
import { join } from "node:path";

export type TraceEvent =
  | { type: "run_start"; t: number; model: string; input: string; data: string }
  | { type: "model"; t: number; step: number; ms: number; finishReason?: string; inputTokens?: number; outputTokens?: number; toolCalls: string[]; text?: string }
  | { type: "tool"; t: number; step: number; name: string; args: unknown; ms: number; ok: boolean; result: string }
  | { type: "run_end"; t: number; ms: number; steps: number; judgeCalls: number; inputTokens: number; outputTokens: number; toolCalls: number; outcome: string };

const short = (v: unknown, n = 160) => {
  const s = typeof v === "string" ? v : JSON.stringify(v);
  return s.length > n ? s.slice(0, n) + "…" : s;
};

export class Tracer {
  readonly events: TraceEvent[] = [];
  readonly file: string | null;
  private step = 1;
  private lastMark = performance.now();
  private toolMsThisStep = 0; // kept for compatibility; latency uses the wall-clock span below
  private firstToolStart: number | null = null; // tools can run in parallel, so use their wall-clock span
  private lastToolEnd: number | null = null;
  private readonly started = performance.now();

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

  start(model: string, input: string, data: string) {
    this.push({ type: "run_start", t: this.now(), model, input, data });
    if (this.echo) console.log(`\n▶ run  model=${model}  data=${data}\n  input: ${short(input, 200)}`);
  }

  /** Wrap a tool body so its timing, args and result land in the trace. */
  async tool<T>(name: string, args: unknown, fn: () => Promise<T> | T): Promise<T> {
    const t0 = performance.now();
    this.firstToolStart ??= t0;
    try {
      const res = await fn();
      const ms = Math.round(performance.now() - t0);
      this.toolMsThisStep += ms;
      this.lastToolEnd = Math.max(this.lastToolEnd ?? 0, performance.now());
      this.push({ type: "tool", t: this.now(), step: this.step, name, args, ms, ok: true, result: short(res, 300) });
      if (this.echo) console.log(`    ↳ tool ${name}(${short(args, 80)})  ${ms}ms  → ${short(res, 110)}`);
      return res;
    } catch (err: any) {
      const ms = Math.round(performance.now() - t0);
      this.toolMsThisStep += ms;
      this.lastToolEnd = Math.max(this.lastToolEnd ?? 0, performance.now());
      this.push({ type: "tool", t: this.now(), step: this.step, name, args, ms, ok: false, result: String(err?.message ?? err) });
      if (this.echo) console.log(`    ↳ tool ${name}(${short(args, 80)})  ${ms}ms  ✗ ${err?.message ?? err}`);
      throw err;
    }
  }

  /** Called after each model step (model call + the tools it requested). */
  modelStep(s: { finishReason?: string; usage?: any; toolCalls?: any[]; text?: string }) {
    const now = performance.now();
    // Model time = step wall time minus the wall-clock span during which tools were running.
    const toolSpan = this.firstToolStart !== null && this.lastToolEnd !== null ? this.lastToolEnd - this.firstToolStart : 0;
    const ms = Math.max(0, Math.round(now - this.lastMark - toolSpan));
    const toolCalls = (s.toolCalls ?? []).map((c: any) => c?.payload?.toolName ?? c?.toolName ?? "?");
    const e: TraceEvent = {
      type: "model", t: this.now(), step: this.step, ms,
      finishReason: s.finishReason,
      inputTokens: s.usage?.inputTokens ?? s.usage?.promptTokens,
      outputTokens: s.usage?.outputTokens ?? s.usage?.completionTokens,
      toolCalls,
      text: s.text ? short(s.text, 300) : undefined,
    };
    this.push(e);
    if (this.echo) console.log(`  ● step ${this.step}  model ${ms}ms  tokens in=${e.inputTokens ?? "?"} out=${e.outputTokens ?? "?"}  → ${toolCalls.length ? toolCalls.join(", ") : e.finishReason}`);
    this.step++;
    this.lastMark = now;
    this.toolMsThisStep = 0;
    this.firstToolStart = null;
    this.lastToolEnd = null;
  }

  /** A model call made inside a tool (the AI judge). Counted in the run's token totals. */
  subModel(label: string, ms: number, usage: any) {
    const e: TraceEvent = {
      type: "model", t: this.now(), step: this.step, ms,
      inputTokens: usage?.inputTokens ?? usage?.promptTokens, outputTokens: usage?.outputTokens ?? usage?.completionTokens,
      toolCalls: [], text: label,
    };
    this.push(e);
    if (this.echo) console.log(`      ◆ ${label}  model ${ms}ms  tokens in=${e.inputTokens ?? "?"} out=${e.outputTokens ?? "?"}`);
  }

  end(outcome: string) {
    const models = this.events.filter((e) => e.type === "model") as Extract<TraceEvent, { type: "model" }>[];
    const agentSteps = models.filter((m) => !m.text?.startsWith("judge:")).length;
    const tools = this.events.filter((e) => e.type === "tool");
    const e: TraceEvent = {
      type: "run_end", t: this.now(), ms: this.now(), steps: agentSteps, judgeCalls: models.length - agentSteps,
      inputTokens: models.reduce((n, m) => n + (m.inputTokens ?? 0), 0),
      outputTokens: models.reduce((n, m) => n + (m.outputTokens ?? 0), 0),
      toolCalls: tools.length, outcome,
    };
    this.push(e);
    if (this.echo) console.log(`■ end  ${outcome}  ${e.steps} agent steps, ${e.judgeCalls} judge calls, ${e.toolCalls} tool calls, tokens in=${e.inputTokens} out=${e.outputTokens}, ${(e.ms / 1000).toFixed(1)}s`);
    return e;
  }
}
