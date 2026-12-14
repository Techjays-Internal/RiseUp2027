import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { ev, healthResponse, jsonResponse, mockFetch, renderWithQuery } from "../../test/utils";
import { TraceDrawer, traceTotals } from "./TraceDrawer";

const EVENTS = [
  ev(1, "run_start", { mode: "api_chat" }),
  ev(2, "user_message", { text: "My headphones broke" }),
  ev(3, "model_call", {
    step: 1,
    latency_ms: 4200,
    input_tokens: 3000,
    output_tokens: 120,
    est_cost_usd: 0.0108,
    tool_calls: [{ name: "verify_customer" }],
  }),
  ev(4, "tool_call", { name: "verify_customer", ok: true, latency_ms: 2, args: { email: "x" }, result: { ok: true } }),
  ev(5, "tool_call", {
    name: "resolve_case",
    ok: false,
    latency_ms: 1,
    args: { action: "refund" },
    result: { ok: false, error: "Policy does not allow 'refund'" },
  }),
  ev(6, "model_call", { step: 2, latency_ms: 3800, input_tokens: 3500, output_tokens: 80, est_cost_usd: 0.0117, tool_calls: [] }),
  ev(7, "agent_reply", { text: "I can offer a replacement." }),
  ev(8, "turn_summary", { model_calls: 2 }),
];

const HEALTH = { "GET /api/health": () => jsonResponse(healthResponse()) };

describe("traceTotals", () => {
  it("sums model calls, tool calls, tokens, time and cost", () => {
    expect(traceTotals(EVENTS)).toEqual({
      modelCalls: 2,
      toolCalls: 2,
      inputTokens: 6500,
      outputTokens: 200,
      tokens: 6700,
      cost: expect.closeTo(0.0225, 6),
      modelMs: 8000,
    });
  });
});

describe("TraceDrawer", () => {
  it("renders nothing when closed", () => {
    const fetchMock = mockFetch({});
    renderWithQuery(<TraceDrawer runId="run-1" open={false} onClose={() => {}} />);
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("shows totals and every step of the conversation", async () => {
    mockFetch({ ...HEALTH, "GET /api/traces/run-1": () => jsonResponse({ run_id: "run-1", events: EVENTS }) });
    renderWithQuery(<TraceDrawer runId="run-1" open onClose={() => {}} />);

    expect(await screen.findByText("My headphones broke")).toBeInTheDocument();
    expect(screen.getByText("6,500")).toBeInTheDocument(); // input tokens tile
    expect(screen.getByText("200")).toBeInTheDocument(); // output tokens tile
    expect(screen.getByText("8.0s")).toBeInTheDocument(); // model time tile
    expect(screen.getByText("Model call 1")).toBeInTheDocument();
    expect(screen.getByText("Replied to the customer")).toBeInTheDocument();
    expect(screen.getByText("I can offer a replacement.")).toBeInTheDocument();
    expect(screen.getAllByText("verify_customer")).toHaveLength(2); // chip + tool row
  });

  it("flags refused tool calls", async () => {
    mockFetch({ ...HEALTH, "GET /api/traces/run-1": () => jsonResponse({ run_id: "run-1", events: EVENTS }) });
    renderWithQuery(<TraceDrawer runId="run-1" open onClose={() => {}} />);
    expect(await screen.findByText("refused")).toBeInTheDocument();
    const refusedRow = screen.getByText("resolve_case").closest("li");
    expect(refusedRow).toHaveAttribute("data-kind", "refused");
  });

  it("shows an error if the trace can't be loaded", async () => {
    mockFetch({ ...HEALTH, "GET /api/traces/run-1": () => jsonResponse({ detail: "Trace not found" }, 404) });
    renderWithQuery(<TraceDrawer runId="run-1" open onClose={() => {}} />);
    expect(await screen.findByText("404: Trace not found")).toBeInTheDocument();
  });

  it("shows the step in progress and the trace file while a turn is running", async () => {
    mockFetch({ ...HEALTH, "GET /api/traces/run-1": () => jsonResponse({ run_id: "run-1", events: EVENTS.slice(0, 2) }) });
    renderWithQuery(<TraceDrawer runId="run-1" open live onClose={() => {}} />);
    expect(await screen.findByText("Model call in progress")).toBeInTheDocument();
    expect(screen.getByText("traces/run-1.jsonl")).toBeInTheDocument();
  });

  it("closes with the button, the backdrop and Escape", async () => {
    mockFetch({ ...HEALTH, "GET /api/traces/run-1": () => jsonResponse({ run_id: "run-1", events: [] }) });
    const onClose = vi.fn();
    renderWithQuery(<TraceDrawer runId="run-1" open onClose={onClose} />);
    await userEvent.click(screen.getByRole("button", { name: "Close trace" }));
    await userEvent.click(screen.getByTestId("scrim"));
    await userEvent.keyboard("{Escape}");
    expect(onClose).toHaveBeenCalledTimes(3);
  });
});
