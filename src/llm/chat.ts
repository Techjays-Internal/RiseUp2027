// Minimal OpenAI Chat Completions client over fetch. No SDK on purpose: this is the
// "raw loop" week-1 baseline, so every request/response detail is visible here.
import type { Config } from '../config.ts';
import { backoffMs, retryable, sleep } from '../agent/harness.ts';

export interface ToolCall { id: string; type: 'function'; function: { name: string; arguments: string } }
export type Message =
  | { role: 'system' | 'user'; content: string }
  | { role: 'assistant'; content: string | null; tool_calls?: ToolCall[] }
  | { role: 'tool'; tool_call_id: string; content: string };

export interface Usage { prompt_tokens: number; completion_tokens: number; total_tokens: number }
export interface ChatResult { message: Extract<Message, { role: 'assistant' }>; usage: Usage; ms: number; requestId?: string }

export class LlmError extends Error {
  constructor(message: string, readonly status?: number, readonly code?: string, readonly retryAfterSec?: number) {
    super(message);
  }
}

export interface ChatOptions {
  /** "required" for the scanner (every step is a tool call); "auto" for the attack harness's target agent. */
  toolChoice?: 'required' | 'auto';
  /** One call per step is the most reliable on SubAPI's emulated tool calling. */
  parallelToolCalls?: boolean;
  /** Called before each retry, so the trace can record it. */
  onRetry?: (attempt: number, waitMs: number, err: LlmError) => void;
}

/** One model call with retries: 429 / 5xx / timeouts / dropped connections back off and try again (Week 2 harness). */
export async function chat(cfg: Config, messages: Message[], tools: unknown[], opts: ChatOptions = {}): Promise<ChatResult> {
  for (let attempt = 0; ; attempt++) {
    try {
      return await chatOnce(cfg, messages, tools, opts);
    } catch (e) {
      const err = e as LlmError;
      // A long Retry-After means the subscription window is used up (SubAPI pauses the provider): fail fast.
      const longPause = err.status === 429 && (err.retryAfterSec ?? 0) > 120;
      if (attempt >= cfg.maxRetries || longPause || !retryable(err.status, err.code)) throw err;
      const wait = backoffMs(attempt, err.retryAfterSec);
      opts.onRetry?.(attempt + 1, wait, err);
      await sleep(wait);
    }
  }
}

async function chatOnce(cfg: Config, messages: Message[], tools: unknown[], opts: ChatOptions): Promise<ChatResult> {
  const t0 = performance.now();
  let res: Response;
  try {
    res = await fetch(`${cfg.baseUrl}/chat/completions`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${cfg.apiKey}` },
      body: JSON.stringify({
        model: cfg.model,
        messages,
        tools,
        tool_choice: opts.toolChoice ?? 'required', // scanner: every turn must be a tool call; `finish` ends the run
        parallel_tool_calls: opts.parallelToolCalls ?? false,
      }),
      signal: AbortSignal.timeout(cfg.requestTimeoutMs),
    });
  } catch (e) {
    const err = e as Error & { cause?: { code?: string } };
    if (err.name === 'TimeoutError') throw new LlmError(`model request timed out after ${cfg.requestTimeoutMs} ms`, undefined, 'timeout');
    throw new LlmError(`cannot reach ${cfg.baseUrl} (${err.cause?.code ?? err.message}). Is SubAPI running? Try: npm run preflight`, undefined, 'unreachable');
  }
  const ms = Math.round(performance.now() - t0);
  const body = (await res.json().catch(() => null)) as any;
  if (!res.ok) {
    const retry = Number(res.headers.get('retry-after')) || undefined;
    throw new LlmError(`model request failed: ${res.status} ${body?.error?.code ?? ''} ${body?.error?.message ?? ''}`.trim(), res.status, body?.error?.code, retry);
  }
  const message = body?.choices?.[0]?.message;
  if (!message || message.role !== 'assistant') throw new LlmError('model response had no assistant message', res.status, 'bad_response');
  const u = body.usage ?? {};
  return {
    message: { role: 'assistant', content: message.content ?? null, ...(message.tool_calls?.length ? { tool_calls: message.tool_calls } : {}) },
    usage: { prompt_tokens: u.prompt_tokens ?? 0, completion_tokens: u.completion_tokens ?? 0, total_tokens: u.total_tokens ?? 0 },
    ms,
    requestId: res.headers.get('x-request-id') ?? undefined,
  };
}
