// Dashboard settings. Every value can be overridden at build time with a VITE_TELLTALE_* env var;
// defaults suit the local demo (the dashboard is served by telltale-server, same origin).
const env = import.meta.env;

function num(value: string | undefined, fallback: number): number {
  const parsed = Number(value);
  return value !== undefined && value !== "" && Number.isFinite(parsed) ? parsed : fallback;
}

export interface DashboardConfig {
  /** API origin; empty = same origin as the dashboard. */
  apiBase: string;
  /** Health re-check interval while the server is unreachable (ms). */
  healthRetryMs: number;
  /** SSE reconnect backoff: first delay, cap (ms). */
  streamBackoffMinMs: number;
  streamBackoffMaxMs: number;
  /** How long a live-inserted finding stays highlighted (ms). */
  liveHighlightMs: number;
  /** Search box debounce (ms). */
  searchDebounceMs: number;
  /** Findings per page. */
  pageSize: number;
}

export const config: DashboardConfig = {
  apiBase: env.VITE_TELLTALE_API_BASE ?? "",
  healthRetryMs: num(env.VITE_TELLTALE_HEALTH_RETRY_MS, 5000),
  streamBackoffMinMs: num(env.VITE_TELLTALE_STREAM_BACKOFF_MIN_MS, 1000),
  streamBackoffMaxMs: num(env.VITE_TELLTALE_STREAM_BACKOFF_MAX_MS, 30000),
  liveHighlightMs: num(env.VITE_TELLTALE_LIVE_HIGHLIGHT_MS, 4000),
  searchDebounceMs: num(env.VITE_TELLTALE_SEARCH_DEBOUNCE_MS, 250),
  pageSize: num(env.VITE_TELLTALE_PAGE_SIZE, 50),
};
