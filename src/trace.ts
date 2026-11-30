import { appendFileSync, mkdirSync } from "node:fs";
import { join, resolve } from "node:path";

// Secret shapes only. Long ordinary text (a fuzzer's 300-letter title) is evidence and stays.
const SECRETS = [
  /sk-[A-Za-z0-9_-]{8,}/g, // Anthropic and OpenAI keys
  /AIza[A-Za-z0-9_-]{20,}/g, // Google keys
  /\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}|\bgithub_pat_[A-Za-z0-9_]{20,}/g, // GitHub tokens
  /\b(?:AKIA|ASIA)[A-Z0-9]{16}\b/g, // AWS access key ids
  /\bxox[abposr]-[A-Za-z0-9-]{10,}/g, // Slack tokens
  /\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}/g, // JWTs
  /-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----/g,
  /(Bearer\s+)[A-Za-z0-9._~+/-]{16,}=*/g,
];

export const redact = (text: string): string =>
  SECRETS.reduce((t, re) => t.replace(re, (_m, prefix) => `${typeof prefix === "string" ? prefix : ""}[redacted]`), text);

/** One run folder; every model message, tool call and tool result goes to trace.jsonl with its time. */
export function startRun(runs: string, persona: string) {
  const dir = join(resolve(runs), `${new Date().toISOString().replace(/[:.]/g, "-")}-${persona}`);
  mkdirSync(join(dir, "evidence"), { recursive: true });
  const started = Date.now();
  return {
    dir,
    add: (line: string) => appendFileSync(join(dir, "trace.jsonl"), redact(`{"ms":${Date.now() - started},"event":${line}}`) + "\n"),
  };
}
