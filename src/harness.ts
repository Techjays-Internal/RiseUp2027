// The harness around every tool call. In order, for each call:
//   1. loop guard     same tool + same arguments for the 3rd time → refused with a hint (the agent is going in circles)
//   2. budget guard   run already over its cost cap → refused (the run is also being stopped)
//   3. fault injection (tests only) make a tool throw / hang / return garbage / return nothing
//   4. timeout        each tool has a time limit; a hung tool becomes an error instead of a stuck run
//   5. error shaping  any failure becomes { ok:false, error, retryable, hint } the model can act on, never a stack trace
// Every decision is recorded in the trace as a `guard` event.
import type { GuardKind, Tracer } from "./trace.ts";

export type ChaosMode = "throw" | "timeout" | "garbage" | "empty";
/** Deliberate fault for robustness tests (CLI --chaos / eval cases only; never accepted from the HTTP API). */
export interface Chaos { tool: string; mode: ChaosMode; times?: number }

export interface ToolError { ok: false; error: string; retryable: boolean; hint: string }

export const toolError = (error: string, retryable: boolean, hint: string): ToolError => ({ ok: false, error, retryable, hint });

const LOOP_LIMIT = 2; // identical calls allowed; the next one is refused
const DEFAULT_TIMEOUT_MS = 20_000;

export interface HarnessOptions {
  maxCostUsd: number;
  toolTimeoutMs?: Partial<Record<string, number>>;
  chaos?: Chaos[];
}

class TimeoutError extends Error {}

export class Harness {
  private calls = new Map<string, number>();
  private chaosLeft: { c: Chaos; left: number }[];
  readonly stats = { loopsBlocked: 0, budgetRefusals: 0, timeouts: 0, toolErrors: 0, chaosInjected: 0 };

  constructor(private readonly tracer: Tracer, private readonly opts: HarnessOptions) {
    this.chaosLeft = (opts.chaos ?? []).map((c) => ({ c, left: c.times ?? Infinity }));
  }

  private note(kind: GuardKind, detail: string, tool: string) {
    this.tracer.guard(kind, detail, tool);
  }

  private takeChaos(tool: string): ChaosMode | null {
    const hit = this.chaosLeft.find((x) => x.c.tool === tool && x.left > 0);
    if (!hit) return null;
    hit.left--;
    this.stats.chaosInjected++;
    this.note("chaos", `injected fault: ${hit.c.mode}`, tool);
    return hit.c.mode;
  }

  /**
   * Run a tool body under the harness. `garbage` and `empty` describe what this tool returns under those faults
   * (so each tool's own validation is what gets tested).
   */
  async run<T>(
    name: string,
    args: unknown,
    body: () => Promise<T> | T,
    faults: { garbage?: () => T; empty?: () => T } = {},
  ): Promise<T | ToolError> {
    return this.tracer.tool(name, args, async () => {
      // 1. loop guard
      const key = `${name}:${JSON.stringify(args ?? {})}`;
      const n = (this.calls.get(key) ?? 0) + 1;
      this.calls.set(key, n);
      if (n > LOOP_LIMIT) {
        this.stats.loopsBlocked++;
        this.note("loop", `${name} called ${n} times with the same arguments`, name);
        return toolError(`loop_detected: ${name} was already called ${n - 1} times with these arguments`, false,
          "Use the earlier result, move on to the next page, or call submit_report.");
      }
      // 2. budget guard
      if (this.tracer.costUsd >= this.opts.maxCostUsd) {
        this.stats.budgetRefusals++;
        this.note("budget", `refused: run cost ${this.tracer.costUsd.toFixed(5)} ≥ cap ${this.opts.maxCostUsd}`, name);
        return toolError("budget_exceeded: this run has used its cost budget", false, "Call submit_report now with what you have.");
      }
      // 3. fault injection (tests)
      const chaos = this.takeChaos(name);
      if (chaos === "garbage" && faults.garbage) return faults.garbage();
      if (chaos === "empty" && faults.empty) return faults.empty();
      const limit = this.opts.toolTimeoutMs?.[name] ?? DEFAULT_TIMEOUT_MS;
      // 4. timeout + 5. error shaping
      try {
        const work = chaos === "throw"
          ? Promise.reject(new Error("simulated failure (injected fault)"))
          : chaos === "timeout"
            ? new Promise<T>((r) => setTimeout(() => r(undefined as T), limit + 1_000))
            : Promise.resolve().then(body);
        let timer: ReturnType<typeof setTimeout> | undefined;
        const res = await Promise.race([
          work,
          new Promise<never>((_, rej) => { timer = setTimeout(() => rej(new TimeoutError(`timed out after ${limit} ms`)), limit); }),
        ]).finally(() => clearTimeout(timer));
        return res;
      } catch (err) {
        const msg = err instanceof Error ? err.message : String(err);
        if (err instanceof TimeoutError) {
          this.stats.timeouts++;
          this.note("timeout", msg, name);
          return toolError(`${name} ${msg}`, true, "Retry once; if it fails again, skip this item and say so in the report.");
        }
        this.stats.toolErrors++;
        this.note("tool_error", msg, name);
        return toolError(`${name} failed: ${msg}`, true, "Retry once; if it fails again, continue with other tools/pages and mention the gap in the report.");
      }
    });
  }
}
