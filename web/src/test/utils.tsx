import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import type { ReactElement } from "react";
import { vi } from "vitest";
import type { ChatResponse, TraceEvent } from "../api/types";

/** Render with a fresh QueryClient (no retries, no cache sharing between tests). */
export function renderWithQuery(ui: ReactElement) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(<QueryClientProvider client={client}>{ui}</QueryClientProvider>);
}

export function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

type Handler = (url: string, init?: RequestInit) => Response | Promise<Response>;

/** Replace global fetch with a route table: { "POST /api/chat": handler, "GET /api/health": handler }. */
export function mockFetch(routes: Record<string, Handler>) {
  const fn = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    const key = `${(init?.method ?? "GET").toUpperCase()} ${url.split("?")[0]}`;
    const match = Object.entries(routes).find(([k]) => key === k || (k.endsWith("*") && key.startsWith(k.slice(0, -1))));
    if (!match) throw new Error(`Unexpected fetch: ${key}`);
    return match[1](url, init);
  });
  vi.stubGlobal("fetch", fn);
  return fn;
}

export function chatResponse(overrides: Partial<ChatResponse> = {}): ChatResponse {
  return {
    session_id: "sess-1",
    run_id: "run-1",
    reply: "Thanks, you're verified.",
    stage: { code: "VERIFIED", label: "Verified", action: null, order_id: null },
    turn: { model_calls: 3, tool_calls: 2, total_tokens: 11000, est_cost_usd: 0.04, wall_ms: 12500 },
    ...overrides,
  };
}

export function ev(seq: number, event: string, data: Record<string, unknown> = {}): TraceEvent {
  return { run_id: "run-1", seq, event, ts: "2026-12-04T10:00:00Z", ...data };
}
