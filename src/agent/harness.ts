// Week 2 harness: the runtime rules around the model, shared by both engines.
//   - budgets: step cap + token cap, a low-budget warning, and "only record/finish" on the last step
//   - context control: old, long tool results are replaced by a stub so the history stops growing
//   - cost: an API-equivalent estimate from token counts
//   - retry policy: which model errors are worth retrying and how long to wait
import type { Config } from '../config.ts';

export const FINAL_TOOLS = ['record_finding', 'finish'] as const;

export interface BudgetState { step: number; maxSteps: number; tokens: number; maxTokens: number }

/** Steps left including the one about to run (step is 1-based). */
export const stepsLeft = (b: BudgetState) => b.maxSteps - b.step + 1;

/** True when the run should be told to wrap up: 3 or fewer steps left, or 80% of the token budget used. */
export function lowBudget(b: BudgetState): boolean {
  return stepsLeft(b) <= 3 || b.tokens >= 0.8 * b.maxTokens;
}

/** True on the last step (or when tokens are nearly gone): only record_finding / finish may be called. */
export function finalStep(b: BudgetState): boolean {
  return stepsLeft(b) <= 1 || b.tokens >= 0.95 * b.maxTokens;
}

export function budgetNote(b: BudgetState): string {
  const left = stepsLeft(b);
  const pct = Math.round((b.tokens / b.maxTokens) * 100);
  return finalStep(b)
    ? `[budget] This is your LAST step (${pct}% of the token budget used). Do not read or search any more. Record every issue you have already verified with record_finding, then call finish.`
    : `[budget] ${left} step(s) left, ${pct}% of the token budget used. Stop exploring soon: record the issues you have verified, then call finish.`;
}

export function estimateCost(cfg: Pick<Config, 'priceInPerM' | 'priceOutPerM'>, promptTokens: number, completionTokens: number): number {
  return Math.round(((promptTokens * cfg.priceInPerM + completionTokens * cfg.priceOutPerM) / 1_000_000) * 10_000) / 10_000;
}

/** Stub that replaces a trimmed tool result. Keeps the first line (e.g. the file name) so the model knows what it was. */
export function trimStub(content: string): string {
  const first = content.split('\n', 1)[0].slice(0, 120);
  return `[trimmed by harness to save context: ${content.length} chars${first ? ` starting "${first}"` : ''}. Re-read or search again if you still need it.]`;
}

/**
 * Generic history trimming. Given the tool-result slots in order (oldest first), returns the indexes to trim:
 * every result except the newest `keep`, and only those longer than `over` chars.
 */
export function indexesToTrim(lengths: number[], keep: number, over: number): number[] {
  const out: number[] = [];
  for (let i = 0; i < lengths.length - keep; i++) if (lengths[i] > over) out.push(i);
  return out;
}

/** Errors worth retrying: rate limits, gateway/server errors, timeouts, broken connections. */
export function retryable(status: number | undefined, code: string | undefined): boolean {
  if (code === 'timeout' || code === 'unreachable') return true;
  if (status === 429 || status === 408) return true;
  return status !== undefined && status >= 500 && status !== 501;
}

/** Backoff for attempt n (0-based): Retry-After if the server sent one (capped), else 2s, 4s, 8s... with jitter. */
export function backoffMs(attempt: number, retryAfterSec?: number): number {
  if (retryAfterSec !== undefined && retryAfterSec > 0) return Math.min(retryAfterSec, 60) * 1000;
  return Math.min(2000 * 2 ** attempt, 30_000) + Math.floor(Math.random() * 500);
}

export const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));
