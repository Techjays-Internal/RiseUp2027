// All runtime settings, read once from the environment (.env is loaded by the npm scripts).
export const TOOL_NAME = 'agentaudit'; // single place to change if the project is renamed

export interface Config {
  provider: 'openai-compatible' | 'anthropic';
  baseUrl: string;
  apiKey: string;
  model: string;
  maxSteps: number;
  requestTimeoutMs: number;
}

function int(name: string, fallback: number, min: number, max: number): number {
  const raw = process.env[name];
  if (raw === undefined || raw === '') return fallback;
  const n = Number(raw);
  if (!Number.isInteger(n) || n < min || n > max) throw new Error(`${name} must be an integer between ${min} and ${max} (got "${raw}")`);
  return n;
}

export function loadConfig(overrides: Partial<Config> = {}): Config {
  const cfg: Config = {
    // openai-compatible: SubAPI (default), OpenAI, OpenRouter, Ollama, vLLM... (all engines)
    // anthropic: native Anthropic API with ANTHROPIC_API_KEY (aisdk engine only)
    provider: process.env.AGENTAUDIT_PROVIDER === 'anthropic' ? 'anthropic' : 'openai-compatible',
    baseUrl: (process.env.OPENAI_BASE_URL || 'http://127.0.0.1:8787/v1').replace(/\/+$/, ''),
    apiKey: process.env.OPENAI_API_KEY || 'local-dev',
    model: process.env.AGENTAUDIT_MODEL || 'claude',
    maxSteps: int('AGENTAUDIT_MAX_STEPS', 25, 1, 200),
    // SubAPI may queue up to 5 min and run up to 2 min per request.
    requestTimeoutMs: int('AGENTAUDIT_REQUEST_TIMEOUT_MS', 180_000, 1_000, 900_000),
  };
  return { ...cfg, ...Object.fromEntries(Object.entries(overrides).filter(([, v]) => v !== undefined)) };
}
