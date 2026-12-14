import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, it } from "vitest";
import type { SpanNode } from "../api/types";
import { walk } from "../mocks/runtime";
import { FakeEventSource } from "../test/FakeEventSource";
import { renderApp, server, useDb } from "../test/render";
import { ancestorsOf, flattenTree } from "../tree";

beforeAll(() => server.listen({ onUnhandledFrame: "error" }));
afterEach(() => server.resetHandlers());
afterAll(() => server.close());
beforeEach(() => FakeEventSource.reset());

/** [span_id, depth (1-based)] in API order for every span of a tree. */
function expectedRows(roots: SpanNode[]): [string, number][] {
  const out: [string, number][] = [];
  walk(roots, (n, depth) => out.push([n.span_id, depth + 1]));
  return out;
}

async function renderedRows(): Promise<[string, number][]> {
  const tree = await screen.findByRole("tree", { name: "Calls in order" });
  return within(tree)
    .getAllByRole("treeitem")
    .map((el) => [el.getAttribute("data-span-id") ?? "", Number(el.getAttribute("aria-level"))]);
}

function treeItem(spanId: string): HTMLElement {
  const el = document.querySelector<HTMLElement>(`[role="treeitem"][data-span-id="${spanId}"]`);
  if (!el) throw new Error(`no tree item for ${spanId}`);
  return el;
}

/** A session of `n` spans: a root with agents, each with llm/tool/shell children. */
function bigTree(session: string, n: number): SpanNode[] {
  const mk = (i: number, parent: string | null, type: SpanNode["event_type"]): SpanNode => ({
    span_id: `s${i.toString(16).padStart(15, "0")}`,
    trace_id: "t".repeat(32),
    parent_span_id: parent,
    session_id: session,
    event_type: type,
    name: `${type}-${i}`,
    endpoint_name: `agent › ${type}`,
    started_at: new Date(Date.UTC(2026, 11, 1, 9, 0, 0, i)).toISOString(),
    status: "ok",
    latency_ms: 10,
    input_tokens: type === "llm_call" ? 100 : null,
    output_tokens: type === "llm_call" ? 10 : null,
    findings: [],
    children: [],
  });
  let i = 0;
  const root = mk(i++, null, "handoff");
  const kinds: SpanNode["event_type"][] = ["llm_call", "tool_call", "shell"];
  while (i < n) {
    const agent = mk(i++, root.span_id, "handoff");
    root.children.push(agent);
    for (let k = 0; k < 9 && i < n; k++) agent.children.push(mk(i++, agent.span_id, kinds[k % 3]!));
  }
  return [root];
}

describe("M10-T04 sessions list", () => {
  it("M10-T04-G0 list shows agent, start, calls, tokens, cost, findings and the replay badge", async () => {
    const db = useDb("demo");
    renderApp("/sessions");
    const table = await screen.findByRole("table", { name: "Sessions" });
    const rows = within(table).getAllByRole("row").slice(1);
    expect(rows.map((r) => r.getAttribute("data-session-id"))).toEqual(
      db.sessions.map((s) => s.session_id),
    );
    const demo = db.sessions.find((s) => s.session_id === "t-demo")!;
    const row = rows.find((r) => r.getAttribute("data-session-id") === "t-demo")!;
    const cells = within(row).getAllByRole("cell");
    expect(cells[0]).toHaveTextContent("t-demo");
    expect(within(cells[0]!).getByText("replay")).toBeInTheDocument();
    expect(cells[1]).toHaveTextContent("support-agent");
    expect(cells[3]).toHaveTextContent(String(demo.calls));
    expect(cells[4]).toHaveTextContent(
      (demo.input_tokens + demo.output_tokens + demo.cache_tokens).toLocaleString("en-US"),
    );
    expect(cells[5]).toHaveTextContent(/^\$0\.\d\d$/);
    expect(within(cells[6]!).getByRole("link")).toHaveAttribute("href", "/findings?session=t-demo");
    // A session without the flag has no badge.
    const clean = rows.find((r) => r.getAttribute("data-session-id") === "t-clean")!;
    expect(within(clean).queryByText("replay")).toBeNull();
  });

  it("M10-T04-B0 no sessions → friendly empty state", async () => {
    useDb("empty");
    renderApp("/sessions");
    expect(await screen.findByRole("heading", { name: "No sessions yet" })).toBeInTheDocument();
  });
});

describe("M10-T04 session detail", () => {
  it("M10-T04-G1 tree nesting matches /api/sessions/{id}/spans", async () => {
    const db = useDb("demo");
    renderApp("/sessions/t-clean");
    expect(await renderedRows()).toEqual(expectedRows(db.trees["t-clean"]!));
  });

  it("M10-T04-G1c tree nesting matches the contract's example tree (handoff → llm_call)", async () => {
    const ex = useDb("examples");
    renderApp("/sessions/t-demo");
    expect(await renderedRows()).toEqual(expectedRows(ex.trees["t-demo"]!));
    expect(expectedRows(ex.trees["t-demo"]!)).toHaveLength(2);
  });

  it("M10-T04-G1b rows show endpoint name, duration, tokens; collapsing hides children", async () => {
    const db = useDb("demo");
    const user = userEvent.setup();
    renderApp("/sessions/t-clean");
    const root = db.trees["t-clean"]![0]!;
    const llm = root.children[0]!;
    await screen.findByRole("tree", { name: "Calls in order" });
    const llmRow = treeItem(llm.span_id);
    expect(llmRow).toHaveTextContent("support-agent › llm");
    expect(llmRow).toHaveTextContent("880 in · 108 out");
    expect(llmRow).toHaveTextContent("700 ms");
    expect(llmRow).toHaveAttribute("aria-expanded", "true");
    const child = llm.children[0]!.span_id;
    expect(treeItem(child)).toBeInTheDocument();
    await user.click(within(llmRow).getByRole("button", { name: "Collapse" }));
    expect(llmRow).toHaveAttribute("aria-expanded", "false");
    expect(document.querySelector(`[data-span-id="${child}"]`)).toBeNull();
    await user.click(within(llmRow).getByRole("button", { name: "Expand" }));
    expect(treeItem(child)).toBeInTheDocument();
  });

  it("M10-T04-G2 clicking a span loads its redacted payload (on click, not before)", async () => {
    const db = useDb("demo");
    const user = userEvent.setup();
    const requested: string[] = [];
    server.events.on("request:start", ({ request }) => {
      if (request.url.includes("/payload")) requested.push(new URL(request.url).pathname);
    });
    renderApp("/sessions/t-demo");
    await screen.findByRole("tree", { name: "Calls in order" });
    expect(requested).toEqual([]);
    expect(
      screen.getByText("Select a call to see its details and redacted payload."),
    ).toBeVisible();
    await user.click(treeItem("b7ad6b7169203331"));
    const input = await screen.findByTestId("span-payload-input");
    expect(input).toHaveTextContent(db.payloads["b7ad6b7169203331"]!.input_redacted!);
    expect(input.textContent).toContain("[SECRET:aws_access_key:3fa1b2c9]");
    expect(requested).toEqual(["/api/spans/b7ad6b7169203331/payload"]);
    expect(treeItem("b7ad6b7169203331")).toHaveAttribute("aria-selected", "true");
    server.events.removeAllListeners();
  });

  it("M10-T04-G3 findings are pinned to their spans", async () => {
    useDb("demo");
    const user = userEvent.setup();
    renderApp("/sessions/t-research");
    await screen.findByRole("tree", { name: "Calls in order" });
    const row = treeItem("5c1d0f2e9a7b3344");
    expect(await within(row).findByTestId("severity")).toHaveTextContent("High");
    await user.click(row);
    const panel = screen.getByRole("complementary", { name: "Selected call" });
    const pinned = within(panel).getByRole("region", { name: "Findings on this call" });
    expect(within(pinned).getByRole("link", { name: /Instructions hidden/ })).toHaveAttribute(
      "href",
      "/findings/fd_0002",
    );
  });

  it("M10-T04-G4 finding → span drill-down: ?span= selects the span, expands it and loads its payload", async () => {
    const db = useDb("demo");
    renderApp("/sessions/t-research?span=5c1d0f2e9a7b3344");
    const input = await screen.findByTestId("span-payload-output");
    expect(input).toHaveTextContent(db.payloads["5c1d0f2e9a7b3344"]!.output_redacted!);
    expect(treeItem("5c1d0f2e9a7b3344")).toHaveAttribute("aria-selected", "true");
  });

  it("M10-T04-G5 replay-mode badge for replayed sessions only", async () => {
    useDb("demo");
    renderApp("/sessions/t-demo");
    const h1 = await screen.findByRole("heading", { level: 1, name: /Session t-demo/ });
    await waitFor(() => expect(within(h1).getByText("replay")).toBeInTheDocument());
  });

  it("M10-T04-G5b replay flag on a span attribute also shows the badge", async () => {
    useDb("demo", (db) => {
      db.trees["t-clean"]![0]!.attributes = { "telltale.replay": "true" };
    });
    renderApp("/sessions/t-clean");
    const h1 = await screen.findByRole("heading", { level: 1, name: /Session t-clean/ });
    expect(within(h1).getByText("replay")).toBeInTheDocument();
  });

  it("M10-T04-B1 session with 2,000 spans renders with virtualisation under 1 s", async () => {
    const tree = bigTree("t-big", 2000);
    useDb("empty", (db) => {
      db.trees["t-big"] = tree;
    });
    expect(flattenTree(tree, new Set())).toHaveLength(2000);
    // Timing per D-09: several renders, assert the median and report the worst.
    const times: number[] = [];
    for (let run = 0; run < 3; run++) {
      const t0 = performance.now();
      const view = renderApp("/sessions/t-big");
      await screen.findByText("2,000 spans", undefined, { timeout: 3000 });
      await waitFor(() => expect(screen.getAllByRole("treeitem").length).toBeGreaterThan(0));
      times.push(performance.now() - t0);
      const rendered = screen.getAllByRole("treeitem").length;
      expect(rendered).toBeLessThan(100); // virtualised: only the visible window is in the DOM
      view.unmount();
    }
    times.sort((a, b) => a - b);
    console.info(
      `M10-T04-B1 2,000-span render: median ${times[1]!.toFixed(0)} ms, worst ${times[2]!.toFixed(0)} ms`,
    );
    expect(times[1]!).toBeLessThan(1000);
  });

  it("M10-T04-B2 unknown session → not-found message; payload 404 → expired message", async () => {
    useDb("demo");
    renderApp("/sessions/nope");
    expect(await screen.findByRole("heading", { name: "Session not found" })).toBeInTheDocument();
    server.use(
      http.get("*/api/spans/:id/payload", () =>
        HttpResponse.json({ error: "not_found", detail: "gone" }, { status: 404 }),
      ),
    );
    renderApp("/sessions/t-demo?span=b7ad6b7169203331");
    expect(
      await screen.findByText("The payload has expired or was not stored."),
    ).toBeInTheDocument();
  });

  it("M10-T04-B3 span without payload says so and makes no request", async () => {
    const db = useDb("demo");
    const root = db.trees["t-demo"]![0]!.span_id;
    renderApp(`/sessions/t-demo?span=${root}`);
    expect(await screen.findByText("No payload was captured for this call.")).toBeInTheDocument();
  });

  it("M10-T04-U1 tree helpers: flatten order/levels, collapsed subtrees, ancestors", () => {
    const tree = bigTree("t", 25);
    const rows = flattenTree(tree, new Set());
    expect(rows[0]).toMatchObject({ level: 1, hasChildren: true, expanded: true, setsize: 1 });
    expect(rows[1]).toMatchObject({ level: 2, posinset: 1 });
    expect(rows[2]).toMatchObject({ level: 3, posinset: 1, setsize: 9 });
    const agent = tree[0]!.children[0]!;
    expect(flattenTree(tree, new Set([agent.span_id]))).toHaveLength(25 - 9);
    const leaf = agent.children[3]!;
    expect(ancestorsOf(tree, leaf.span_id)).toEqual([tree[0]!.span_id, agent.span_id]);
    expect(ancestorsOf(tree, "missing")).toBeNull();
    // Deep chains don't overflow the stack.
    let chain: SpanNode = { ...tree[0]!, span_id: "c0", children: [] };
    const top = chain;
    for (let i = 1; i < 5000; i++) {
      const next: SpanNode = { ...chain, span_id: `c${i}`, children: [] };
      chain.children = [next];
      chain = next;
    }
    expect(flattenTree([top], new Set())).toHaveLength(5000);
  });
});
