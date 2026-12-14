import { screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { ev, healthResponse, jsonResponse, mockFetch, renderWithQuery, requests } from "../../test/utils";
import { RunPanel } from "./RunPanel";
import { groupTurns, runningLabel, toolStatus } from "./RunView";

const model = (seq: number, step: number, tool_calls: { name: string }[], text = "") =>
  ev(seq, "model_call", { step, latency_ms: 4000, input_tokens: 3000, output_tokens: 100, est_cost_usd: 0.0105, tool_calls, text });

// A case-mode run: verify, open the case, a refused action, then an action held for the customer's yes.
const EVENTS = [
  ev(1, "run_start", { mode: "api_chat" }),
  ev(2, "user_message", { text: "Refund my headphones, order A1001" }),
  model(3, 1, [{ name: "verify_customer" }, { name: "open_case" }]),
  ev(4, "tool_call", { name: "verify_customer", ok: true, latency_ms: 2, args: { email: "x" }, result: { ok: true } }),
  ev(5, "tool_call", {
    name: "open_case",
    ok: true,
    latency_ms: 3,
    args: { order_id: "A1001" },
    result: { ok: true, options: [{ id: "exchange" }, { id: "repair" }], not_available: [{ id: "refund" }], facts: {} },
  }),
  model(6, 2, [{ name: "act" }]),
  ev(7, "tool_call", {
    name: "act",
    ok: false,
    latency_ms: 1,
    args: { action_id: "refund" },
    result: { ok: false, error: "Refund is not available for this order", rule_ids: ["R2", "R4"] },
  }),
  model(8, 3, [], "I can't refund this order, but I can exchange it. Shall I go ahead?"),
  ev(9, "agent_reply", { text: "I can't refund this order, but I can exchange it." }),
  ev(10, "turn_summary", { model_calls: 3 }),
  ev(11, "user_message", { text: "ok, exchange it" }),
  model(12, 4, [{ name: "act" }]),
  ev(13, "tool_call", {
    name: "act",
    ok: false,
    latency_ms: 1,
    args: { action_id: "exchange" },
    result: { ok: false, needs_confirmation: true, rule_ids: ["P3"] },
  }),
  ev(14, "empty_reply", { step: 4 }),
  ev(15, "skill_loaded", { skill: "returns", active: ["returns"], unloaded: [] }),
  ev(16, "budget_handoff", { action: "escalate", rule_ids: ["P4"], reason: "step budget reached" }),
  ev(17, "error", { where: "model_call", message: "gateway timeout" }),
];

const render = (events = EVENTS, live = false) => {
  const fetchMock = mockFetch({
    "GET /api/health": () => jsonResponse(healthResponse({ agent_mode: "case" })),
    "GET /api/traces/run-1": () => jsonResponse({ run_id: "run-1", events }),
  });
  renderWithQuery(<RunPanel runId="run-1" live={live} />);
  return fetchMock;
};

const row = (text: string) => screen.getByText(text).closest("li") as HTMLElement;

describe("trace helpers", () => {
  it("tells ok, refused and waiting tool calls apart", () => {
    expect(toolStatus(EVENTS[3])).toBe("ok");
    expect(toolStatus(EVENTS[6])).toBe("refused");
    expect(toolStatus(EVENTS[12])).toBe("waiting"); // the confirm gate is a hold, not a refusal
  });

  it("groups events by customer turn and leaves out bookkeeping events", () => {
    const { before, turns } = groupTurns([ev(1, "run_start"), ev(2, "resumed", { messages: 4 }), ...EVENTS.slice(1)]);
    expect(before.map((e) => e.event)).toEqual(["resumed"]);
    expect(turns.map((t) => t.events.length)).toEqual([8, 7]);
    expect(turns.flatMap((t) => t.events).some((e) => e.event === "turn_summary")).toBe(false);
  });

  it("names the step in progress from the last trace events", () => {
    expect(runningLabel(EVENTS.slice(0, 2))).toBe("Model call in progress");
    expect(runningLabel(EVENTS.slice(0, 3))).toBe("Tool call in progress: verify_customer");
    expect(runningLabel(EVENTS.slice(0, 4))).toBe("Tool call in progress: open_case");
    expect(runningLabel(EVENTS.slice(0, 5))).toBe("Model call in progress");
    expect(runningLabel(EVENTS.slice(0, 8))).toBe("Finishing the reply");
    expect(runningLabel(EVENTS.slice(0, 10))).toBe("Model call in progress"); // next turn, trace not updated yet
  });
});

describe("RunPanel", () => {
  it("shows a plain empty state before a run and fetches no trace", () => {
    const fetchMock = mockFetch({ "GET /api/health": () => jsonResponse(healthResponse()) });
    renderWithQuery(<RunPanel runId={null} live={false} />);
    expect(screen.getByText("Nothing has run yet")).toBeInTheDocument();
    expect(screen.getByText(/every model call and tool call the agent makes will appear here as it happens/)).toBeInTheDocument();
    expect(screen.getByText("not started")).toBeInTheDocument();
    expect(screen.queryByLabelText("Run totals")).not.toBeInTheDocument();
    expect(fetchMock.mock.calls.map(([url]) => String(url))).toEqual(["/api/health"]);
  });

  it("shows the run id, model, agent mode and the trace file path", async () => {
    render();
    expect(await screen.findByText("traces/run-1.jsonl")).toBeInTheDocument();
    expect(screen.getByText("run-1")).toBeInTheDocument();
    expect(await screen.findByText("case")).toBeInTheDocument();
    expect(screen.getByText("claude")).toBeInTheDocument();
  });

  it("shows run totals with input and output tokens apart", async () => {
    render();
    await screen.findByText("Turn 1");
    const totals = screen.getByLabelText("Run totals");
    const tile = (label: string) => within(totals).getByText(label).nextElementSibling;
    expect(tile("Model calls")).toHaveTextContent("4");
    expect(tile("Tool calls")).toHaveTextContent("4");
    expect(tile("Input tokens")).toHaveTextContent("12,000");
    expect(tile("Output tokens")).toHaveTextContent("400");
    expect(tile("Model time")).toHaveTextContent("16.0s");
    expect(tile("API-equivalent cost")).toHaveTextContent("$0.0420");
  });

  it("groups the timeline by customer turn with per-turn counts", async () => {
    render();
    const turn1 = await screen.findByRole("region", { name: "Turn 1" });
    expect(within(turn1).getByText("3 model calls, 3 tool calls, 12.0s")).toBeInTheDocument();
    expect(within(turn1).getByText("Refund my headphones, order A1001")).toBeInTheDocument();
    const turn2 = screen.getByRole("region", { name: "Turn 2" });
    expect(within(turn2).getByText("1 model call, 1 tool call, 4.0s")).toBeInTheDocument();
    expect(within(turn2).getByText("ok, exchange it")).toBeInTheDocument();
  });

  it("shows what each model call cost, asked for and started to say", async () => {
    render();
    const call = (await screen.findByText("Model call 1")).closest("li") as HTMLElement;
    expect(within(call).getByText("4.0s · 3,000 in / 100 out · $0.0105")).toBeInTheDocument();
    expect(within(call).getByText("verify_customer")).toBeInTheDocument();
    expect(within(call).getByText("open_case")).toBeInTheDocument();
    const last = row("Model call 3");
    expect(within(last).getByText("Replied to the customer")).toBeInTheDocument();
    expect(within(last).getByText(/I can't refund this order, but I can exchange it\. Shall I/)).toBeInTheDocument();
  });

  it("marks tool calls as ok, refused or waiting for the customer's yes, with rule chips", async () => {
    render();
    const turn1 = await screen.findByRole("region", { name: "Turn 1" });
    const turn2 = screen.getByRole("region", { name: "Turn 2" });

    const ok = within(turn1).getAllByText("ok")[0].closest("li") as HTMLElement;
    expect(ok).toHaveAttribute("data-kind", "tool");
    expect(within(ok).queryByLabelText("Policy rules")).not.toBeInTheDocument();

    const refused = within(turn1).getByText("refused").closest("li") as HTMLElement;
    expect(refused).toHaveAttribute("data-kind", "refused");
    expect(within(refused).getByText("Refund is not available for this order")).toBeInTheDocument();
    expect(within(within(refused).getByLabelText("Policy rules")).getAllByRole("listitem").map((li) => li.textContent)).toEqual([
      "R2",
      "R4",
    ]);

    const waiting = within(turn2).getByText("waiting for yes").closest("li") as HTMLElement;
    expect(waiting).toHaveAttribute("data-kind", "waiting");
    expect(within(waiting).queryByText("refused")).not.toBeInTheDocument();
    expect(within(waiting).getByText("exchange")).toBeInTheDocument(); // the action id
    expect(within(within(waiting).getByLabelText("Policy rules")).getByText("P3")).toBeInTheDocument();
  });

  it("summarises the case file and keeps args and result as formatted JSON", async () => {
    render();
    const openCase = (await screen.findByText("Case file: 2 options, 1 not available")).closest("li") as HTMLElement;
    const blocks = [...openCase.querySelectorAll("pre")].map((pre) => pre.textContent);
    expect(blocks[0]).toBe(JSON.stringify({ order_id: "A1001" }, null, 2));
    expect(blocks[1]).toContain('"not_available": [');
  });

  it("shows skill loads, retried empty replies, budget handoffs, errors and the agent reply", async () => {
    render();
    expect(await screen.findByText("Skill loaded")).toBeInTheDocument();
    expect(screen.getByText("Active skills: returns")).toBeInTheDocument();
    expect(row("retried")).toHaveAttribute("data-kind", "note");
    const handoff = row("handed to a person");
    expect(within(handoff).getByText("step budget reached")).toBeInTheDocument();
    expect(within(handoff).getByText("P4")).toBeInTheDocument();
    const error = row("gateway timeout");
    expect(error).toHaveAttribute("data-kind", "error");
    expect(within(error).getByText("error")).toBeInTheDocument();
    expect(within(row("Agent reply")).getByText("I can't refund this order, but I can exchange it.")).toBeInTheDocument();
  });

  it("shows the step in progress while a turn is running", async () => {
    render(EVENTS.slice(0, 3), true);
    const running = (await screen.findByText("Tool call in progress: verify_customer")).closest("li") as HTMLElement;
    expect(running).toHaveAttribute("data-kind", "running");
    expect(screen.getByText("Running")).toBeInTheDocument();
  });

  it("does not poll when idle", async () => {
    const fetchMock = render();
    await screen.findByText("Turn 1");
    await new Promise((r) => setTimeout(r, 1300));
    expect(requests(fetchMock, "GET /api/traces/run-1")).toHaveLength(1);
  });
});
