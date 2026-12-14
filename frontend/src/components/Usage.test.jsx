import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import Usage, { periodEnd } from "./Usage.jsx";

// Synthetic usage rows, shaped like GET /api/usage/summary and /api/usage/calls.
const ROW = { period_start: "2026-02-16", period_label: "2026-02-16..28", calls: 2, input_tokens: 1200 };
const SUMMARY = { period: "fortnight", rows: [{ ...ROW, output_tokens: 340, est_cost_usd: 0.0123, mean_latency_ms: 812.5 }] };
const CALL = { id: 9, source: "healer:qa", model: "claude-sonnet", created_at: "2026-02-20T10:00:00+00:00", input_tokens: 600, output_tokens: 170 };
const DETAIL = { ...CALL, prompt: "Is the fix safe?", payload: "{}", response: "" };

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

describe("period end", () => {
  it("ends a day on itself, a fortnight on the 15th or the month end, and a quarter or year on its last day", () => {
    expect(periodEnd("day", "2026-03-04")).toBe("2026-03-04");
    expect(periodEnd("fortnight", "2026-02-01")).toBe("2026-02-15");
    expect(periodEnd("fortnight", "2026-02-16")).toBe("2026-02-28");
    expect(periodEnd("fortnight", "2028-02-16")).toBe("2028-02-29");
    expect(periodEnd("month", "2026-04-01")).toBe("2026-04-30");
    expect(periodEnd("quarter", "2026-10-01")).toBe("2026-12-31");
    expect(periodEnd("year", "2026-01-01")).toBe("2026-12-31");
  });
});

describe("Usage page", () => {
  it("shows an error, then sums a period, lists its calls and opens one call's text", async () => {
    const routes = {
      "/api/usage/summary?period=month": [503, { error: "the database is not available" }],
      "/api/usage/summary?period=fortnight&source=healer%3Aqa": [200, SUMMARY],
      "/api/usage/calls?from=2026-02-16&to=2026-02-28&source=healer%3Aqa&page=1": [200, { calls: [CALL], more: false }],
      "/api/usage/calls/9": [200, DETAIL],
    };
    vi.spyOn(globalThis, "fetch").mockImplementation(async (url) => {
      const [status, body] = routes[url] || [404, { error: `no route ${url}` }];
      return new Response(JSON.stringify(body), { status });
    });
    render(<Usage />);
    expect(await screen.findByText("the database is not available")).toBeTruthy();
    fireEvent.change(screen.getByLabelText("Period"), { target: { value: "fortnight" } });
    fireEvent.change(screen.getByLabelText("Source"), { target: { value: " healer:qa " } });
    fireEvent.click(screen.getByRole("button", { name: "Show" }));
    fireEvent.click(await screen.findByRole("button", { name: "2026-02-16..28" }));
    expect(screen.getByRole("cell", { name: "$0.0123" })).toBeTruthy();
    expect(screen.getByRole("cell", { name: "813 ms" })).toBeTruthy();
    fireEvent.click(await screen.findByRole("button", { name: /claude-sonnet/ }));
    expect(await screen.findByText("Is the fix safe?")).toBeTruthy();
    expect(screen.getByText(/not kept/)).toBeTruthy();
  });
});
