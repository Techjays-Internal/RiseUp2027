import type { Severity } from "./api/types";

const intFmt = new Intl.NumberFormat("en-US");
const usdFmt = new Intl.NumberFormat("en-US", {
  style: "currency",
  currency: "USD",
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});

export const formatInt = (n: number | null | undefined): string =>
  n === null || n === undefined ? "—" : intFmt.format(n);

export const formatUsd = (n: number | null | undefined): string =>
  n === null || n === undefined ? "—" : usdFmt.format(n);

export const formatPct = (ratio: number | null | undefined): string =>
  ratio === null || ratio === undefined ? "—" : `${Math.round(ratio * 100)}%`;

/** `secret_leak` → `Secret leak`, `llm_call` → `LLM call`. */
export function humanize(id: string): string {
  const text = id.replace(/[_.]+/g, " ").trim();
  return (text.charAt(0).toUpperCase() + text.slice(1)).replace(/\bllm\b/gi, "LLM");
}

export function formatTime(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString("en-US", {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export const SEVERITY_WEIGHT: Record<Severity, number> = { high: 4, medium: 3, low: 2, info: 1 };

/** 812.5 → "813 ms", 6000 → "6.0 s", 125000 → "2m 5s". */
export function formatDuration(ms: number | null | undefined): string {
  if (ms === null || ms === undefined) return "—";
  if (ms < 1000) return `${Math.round(ms)} ms`;
  if (ms < 60_000) return `${(ms / 1000).toFixed(1)} s`;
  const s = Math.round(ms / 1000);
  return `${Math.floor(s / 60)}m ${s % 60}s`;
}

/** Commit SHAs shown at 7 characters. */
export const shortSha = (sha: string): string => sha.slice(0, 7);
