// All runtime settings, read once from the environment (.env is loaded by the npm scripts).
export const TOOL_NAME = 'agentaudit'; // single place to change if the project is renamed

export interface Config {
  provider: 'openai-compatible' | 'anthropic';
  baseUrl: string;
  apiKey: string;
  model: string;
  maxSteps: number;
  /** Stop the run once prompt + completion tokens pass this (stop_reason "budget"). */
  maxTokens: number;
  requestTimeoutMs: number;
  /** Retries per model call on 429 / 5xx / timeout, with exponential backoff (honours Retry-After). */
  maxRetries: number;
  /** Context control: keep this many most recent tool results in full; older long ones are trimmed. */
  keepToolResults: number;
  /** Older tool results longer than this many characters are replaced by a short stub. */
  trimOverChars: number;
  /** API-equivalent price estimate, USD per million tokens (SubAPI itself runs on a subscription). */
  priceInPerM: number;
  priceOutPerM: number;
}

function int(name: string, fallback: number, min: number, max: number): number {
  const raw = process.env[name];
  if (raw === undefined || raw === '') return fallback;
  const n = Number(raw);
  if (!Number.isInteger(n) || n < min || n > max) throw new Error(`${name} must be an integer between ${min} and ${max} (got "${raw}")`);
  return n;
}

function num(name: string, fallback: number): number {
  const raw = process.env[name];
  if (raw === undefined || raw === '') return fallback;
  const n = Number(raw);
  if (!Number.isFinite(n) || n < 0) throw new Error(`${name} must be a non-negative number (got "${raw}")`);
  return n;
}

/**
 * Default per-million-token prices used only for the cost ESTIMATE in reports.
 * They are list prices at the time of writing and change over time: override with
 * AGENTAUDIT_PRICE_IN / AGENTAUDIT_PRICE_OUT in .env. "claude" on SubAPI means sonnet.
 */
export function defaultPrices(model: string): { in: number; out: number } {
  const m = model.toLowerCase();
  if (m.includes('haiku')) return { in: 1, out: 5 };
  if (m.includes('opus')) return { in: 5, out: 25 };
  return { in: 3, out: 15 }; // sonnet and the SubAPI "claude" default
}

export function loadConfig(overrides: Partial<Config> = {}): Config {
  const model = overrides.model ?? (process.env.AGENTAUDIT_MODEL || 'claude');
  const prices = defaultPrices(model);
  const cfg: Config = {
    // openai-compatible: SubAPI (default), OpenAI, OpenRouter, Ollama, vLLM... (all engines)
    // anthropic: native Anthropic API with ANTHROPIC_API_KEY (aisdk engine only)
    provider: process.env.AGENTAUDIT_PROVIDER === 'anthropic' ? 'anthropic' : 'openai-compatible',
    baseUrl: (process.env.OPENAI_BASE_URL || 'http://127.0.0.1:8787/v1').replace(/\/+$/, ''),
    apiKey: process.env.OPENAI_API_KEY || 'local-dev',
    model,
    maxSteps: int('AGENTAUDIT_MAX_STEPS', 25, 1, 200),
    maxTokens: int('AGENTAUDIT_MAX_TOKENS', 600_000, 1_000, 20_000_000),
    // SubAPI may queue up to 5 min and run up to 2 min per request.
    requestTimeoutMs: int('AGENTAUDIT_REQUEST_TIMEOUT_MS', 180_000, 1_000, 900_000),
    maxRetries: int('AGENTAUDIT_MAX_RETRIES', 3, 0, 10),
    keepToolResults: int('AGENTAUDIT_KEEP_TOOL_RESULTS', 4, 1, 100),
    trimOverChars: int('AGENTAUDIT_TRIM_OVER_CHARS', 1_500, 200, 200_000),
    priceInPerM: num('AGENTAUDIT_PRICE_IN', prices.in),
    priceOutPerM: num('AGENTAUDIT_PRICE_OUT', prices.out),
  };
  return { ...cfg, ...Object.fromEntries(Object.entries(overrides).filter(([, v]) => v !== undefined)) };
}
