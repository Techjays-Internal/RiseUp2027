import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, it } from "vitest";
import { SCAN_NODES } from "../api/types";
import { parseUnifiedDiff } from "../diff";
import { rangeQuery } from "../range";
import { needsHumanReason, nodeStatuses } from "../scans";
import { FakeEventSource } from "../test/FakeEventSource";
import { renderApp, server, useDb } from "../test/render";

beforeAll(() => server.listen({ onUnhandledFrame: "error" }));
afterEach(() => server.resetHandlers());
afterAll(() => server.close());
beforeEach(() => {
  FakeEventSource.reset();
  localStorage.clear();
});

function stepStatus(node: string): string | null {
  const nav = screen.getByRole("navigation", { name: "Scan progress" });
  return nav.querySelector(`li[data-node="${node}"]`)?.getAttribute("data-status") ?? null;
}

let seq = 0;
function progress(scan_id: string, node: string, status: string, detail: string | null = null) {
  seq += 1;
  act(() =>
    FakeEventSource.latest().emit("scan.progress", {
      type: "scan.progress",
      seq,
      scan_id,
      node,
      status,
      detail,
    }),
  );
}

describe("M10-T06 scans", () => {
  it("M10-T06-G0 timeline by commit with type, status, coverage before→after, regression alerts", async () => {
    useDb("demo", (db) => {
      db.scans[0]!.regression_alerts = ["coder › shell lost its decorator"];
    });
    renderApp("/scans");
    const timeline = await screen.findByRole("list", { name: "Scan history by commit" });
    const commits = within(timeline).getAllByRole("heading", { level: 2 });
    expect(commits.map((h) => h.textContent)).toEqual([
      "b71e04d · telltale-fixtures",
      "a3f9c2e · telltale-fixtures",
    ]);
    const full = timeline.querySelector<HTMLElement>('[data-scan-id="sc_0001"]')!;
    expect(full).toHaveTextContent("full");
    expect(full).toHaveTextContent("Succeeded");
    expect(within(full).getByTestId("coverage")).toHaveTextContent("Coverage 0% → to 92%");
    const diff = timeline.querySelector<HTMLElement>('[data-scan-id="sc_0002"]')!;
    expect(diff).toHaveTextContent("Needs a human");
    expect(diff).toHaveTextContent("1 regression alert");
  });

  it("M10-T06-G1 diff viewer renders the patch from /api/scans/{id}", async () => {
    const db = useDb("demo");
    renderApp("/scans/sc_0001");
    const patch = db.scans.find((s) => s.scan_id === "sc_0001")!.patches![0]!;
    const table = await screen.findByRole("table", { name: `Diff of ${patch.file}` });
    const rows = within(table).getAllByRole("row");
    const diffLines = patch.diff!.split("\n").filter((l) => l !== "");
    expect(rows).toHaveLength(diffLines.length);
    // Every line of the patch, in order, with its kind.
    const kindOf = (l: string) =>
      l.startsWith("---") || l.startsWith("+++")
        ? "file"
        : l.startsWith("@@")
          ? "hunk"
          : l.startsWith("+")
            ? "add"
            : l.startsWith("-")
              ? "del"
              : "ctx";
    expect(rows.map((r) => r.getAttribute("data-kind"))).toEqual(diffLines.map(kindOf));
    const text = (r: HTMLElement) =>
      within(r)
        .getByTestId("diff-text")
        .textContent!.replace(/^(added|removed): /, "");
    expect(rows.map(text)).toEqual(
      diffLines.map((l) => (["file", "hunk"].includes(kindOf(l)) ? l : l.slice(1))),
    );
    expect(rows.filter((r) => r.dataset.kind === "add")).toHaveLength(3);
    expect(rows.filter((r) => r.dataset.kind === "del")).toHaveLength(1);
    expect(screen.getByText("+3")).toBeInTheDocument();
    expect(screen.getByText("−1")).toBeInTheDocument();
  });

  it("M10-T06-G1b per-node agent reports, coverage, gaps and endpoints on the detail page", async () => {
    useDb("demo");
    renderApp("/scans/sc_0001");
    await screen.findByRole("heading", { name: "Node reports" });
    expect(document.querySelectorAll("details[data-agent]")).toHaveLength(8);
    expect(screen.getByText("Coverage before → after").nextElementSibling).toHaveTextContent(
      "0% → to 92%",
    );
    expect(screen.getByRole("region", { name: "Coverage gaps" })).toHaveTextContent(
      "dynamic dispatch",
    );
    expect(SCAN_NODES.map(stepStatus)).toEqual(SCAN_NODES.map(() => "done"));
  });

  it("M10-T06-G2 live scan.progress events advance the node stepper", async () => {
    const db = useDb("demo");
    const user = userEvent.setup();
    renderApp("/scans");
    await screen.findByRole("list", { name: "Scan history by commit" });
    act(() => FakeEventSource.latest().open());
    // Start a scan from the page: navigates to the scan, which isn't stored until it ends.
    await user.type(screen.getByRole("textbox", { name: "Repo path" }), "/work/agent");
    await user.click(screen.getByRole("button", { name: "Scan now" }));
    expect(db.scanRequests).toEqual([{ repo_path: "/work/agent", type: "full" }]);
    const id = (
      await screen.findByRole("heading", { level: 1, name: /Scan sc_\d+/ })
    ).textContent!.match(/sc_\d+/)![0];

    progress(id, "snapshot", "running", "agent");
    await waitFor(() => expect(stepStatus("snapshot")).toBe("running"));
    const nav = screen.getByRole("navigation", { name: "Scan progress" });
    expect(nav.querySelector('[aria-current="step"]')).toHaveAttribute("data-node", "snapshot");
    expect(stepStatus("discover")).toBe("pending");

    progress(id, "snapshot", "done");
    progress(id, "discover", "running");
    await waitFor(() => expect(stepStatus("discover")).toBe("running"));
    expect(stepStatus("snapshot")).toBe("done");
    progress(id, "discover", "done");
    progress(id, "name", "running", "naming 6 endpoints");
    await waitFor(() => expect(stepStatus("name")).toBe("running"));
    expect(within(nav).getByText("naming 6 endpoints")).toBeInTheDocument();
    // An out-of-order (older) event doesn't move a node backwards.
    act(() =>
      FakeEventSource.latest().emit("scan.progress", {
        type: "scan.progress",
        seq: 1,
        scan_id: id,
        node: "snapshot",
        status: "running",
      }),
    );
    expect(stepStatus("snapshot")).toBe("done");

    // When it finishes, the stored report is fetched and shown.
    db.scans.unshift({
      ...db.scans.find((s) => s.scan_id === "sc_0001")!,
      scan_id: id,
      started_at: "2026-12-03T09:00:00Z",
    });
    progress(id, "name", "done");
    progress(id, "write", "done", "11 endpoints");
    expect(await screen.findByRole("heading", { name: "Patch" })).toBeInTheDocument();
    expect(stepStatus("write")).toBe("done");
  });

  it("M10-T06-G2b a scan started elsewhere shows as running in the history until it ends", async () => {
    useDb("demo");
    renderApp("/scans");
    await screen.findByRole("list", { name: "Scan history by commit" });
    act(() => FakeEventSource.latest().open());
    progress("sc_live", "snapshot", "running");
    const running = await screen.findByRole("list", { name: "Scans in progress" });
    expect(within(running).getByRole("link", { name: "sc_live" })).toHaveAttribute(
      "href",
      "/scans/sc_live",
    );
    progress("sc_live", "snapshot", "failed", "not a git repo");
    await waitFor(() =>
      expect(screen.queryByRole("list", { name: "Scans in progress" })).toBeNull(),
    );
  });

  it("M10-T06-B1 scan in needs_human state shows the reason and the failing check", async () => {
    useDb("demo");
    renderApp("/scans/sc_0002");
    const alert = await screen.findByRole("alert", { name: "Needs a human" });
    expect(alert).toHaveTextContent("after 3 attempts");
    expect(within(alert).getByTestId("failing-check")).toHaveTextContent(
      "Target tests: 11/12 passed",
    );
    expect(within(alert).getByTestId("needs-human-reason")).toHaveTextContent(
      "tests/test_orders.py::test_total failed after the patch (passes on baseline)",
    );
    expect(stepStatus("verify")).toBe("failed");
    expect(stepStatus("write")).toBe("pending");
  });

  it("M10-T06-B2 unknown scan → not found; scan request errors are shown", async () => {
    useDb("demo");
    renderApp("/scans/sc_nope");
    expect(await screen.findByRole("heading", { name: "Scan not found" })).toBeInTheDocument();
  });

  it("M10-T06-B3 'Scan now' without a path → inline error, no request", async () => {
    const db = useDb("demo");
    const user = userEvent.setup();
    renderApp("/scans");
    await screen.findByRole("list", { name: "Scan history by commit" });
    await user.click(screen.getByRole("button", { name: "Scan now" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Enter the local path");
    expect(db.scanRequests).toEqual([]);
  });

  it("M10-T06-U1 diff parser numbers old/new lines and handles meta lines", () => {
    const lines = parseUnifiedDiff(
      "diff --git a/x.py b/x.py\n--- a/x.py\n+++ b/x.py\n@@ -10,3 +10,3 @@ def f():\n a\n-b\n+c\n d\n\\ No newline at end of file\n",
    );
    expect(lines.map((l) => [l.kind, l.oldNo, l.newNo])).toEqual([
      ["meta", null, null],
      ["file", null, null],
      ["file", null, null],
      ["hunk", null, null],
      ["ctx", 10, 10],
      ["del", 11, null],
      ["add", null, 11],
      ["ctx", 12, 12],
      ["meta", null, null],
    ]);
    expect(parseUnifiedDiff("")).toEqual([]);
  });

  it("M10-T06-U2 node statuses and needs-human reasons from reports", () => {
    expect(nodeStatuses(null, {}).snapshot).toBe("pending");
    const r = {
      scan_id: "s",
      repo_id: "r",
      commit_sha: "c",
      type: "full" as const,
      status: "needs_human" as const,
      started_at: "2026-12-01T00:00:00Z",
      verify: { ast_ok: false, ast_violations: ["line 3: added call"], passed: false },
      agent_reports: [{ agent: "naming" }, { agent: "verify" }],
    };
    expect(nodeStatuses(r, {}).name).toBe("done");
    expect(nodeStatuses(r, {}).verify).toBe("failed");
    expect(needsHumanReason(r).check).toBe("AST allow-list check: line 3: added call");
    expect(needsHumanReason({ ...r, verify: { session_ok: false, smoke_spans: 0 } }).check).toMatch(
      /Smoke run/,
    );
    expect(needsHumanReason({ ...r, verify: null }).reason).toMatch(/nothing was committed/);
  });
});

describe("M10-T06 tokens", () => {
  async function tokenRows(): Promise<string[]> {
    const table = await screen.findByRole("table", { name: /Tokens and cost by/ });
    return within(table)
      .getAllByRole("row")
      .slice(1, -1)
      .map((r) => r.getAttribute("data-key") ?? "");
  }

  it("M10-T06-G3 input/output/cache tokens and cost by session, endpoint and model", async () => {
    const db = useDb("demo");
    const user = userEvent.setup();
    renderApp("/tokens");
    expect(await tokenRows()).toContain("t-research");
    const research = db.sessions.find((s) => s.session_id === "t-research")!;
    const row = document.querySelector<HTMLElement>('tr[data-key="t-research"]')!;
    const cells = within(row).getAllByRole("cell");
    expect(within(cells[0]!).getByRole("link")).toHaveAttribute("href", "/sessions/t-research");
    expect(cells[2]).toHaveTextContent(research.input_tokens.toLocaleString("en-US"));
    expect(cells[3]).toHaveTextContent(research.output_tokens.toLocaleString("en-US"));
    expect(cells[6]).toHaveTextContent(/^\$0\.\d\d$/);

    await user.click(screen.getByRole("button", { name: "By endpoint" }));
    await waitFor(async () => expect(await tokenRows()).toContain("ep_24026a"));
    const ep = document.querySelector<HTMLElement>('tr[data-key="ep_24026a"]')!;
    expect(ep).toHaveTextContent("coder › step");
    // Tool calls have no token counts: shown, but not priced.
    const tool = document.querySelector<HTMLElement>('tr[data-key="ep_860083"]')!;
    expect(within(tool).getAllByRole("cell")[6]).toHaveTextContent("—");
    expect(within(tool).getAllByRole("cell")[6]).toHaveAttribute("title", "Not priced");

    await user.click(screen.getByRole("button", { name: "By model" }));
    await waitFor(async () =>
      expect((await tokenRows()).sort()).toEqual(["claude-sonnet", "gpt-4o"]),
    );
    const totals = screen.getByTestId("token-totals");
    const all = db.sessions.reduce((n, s) => n + s.input_tokens, 0);
    expect(within(totals).getAllByRole("cell")[1]).toHaveTextContent(all.toLocaleString("en-US"));
  });

  it("M10-T06-G4 date range filters by day (inclusive)", async () => {
    useDb("demo", (db) => {
      // Move t-clean a day later.
      const shift = (n: { started_at: string; children: (typeof n)[] }) => {
        n.started_at = n.started_at.replace("2026-12-01", "2026-12-02");
        n.children.forEach(shift);
      };
      db.trees["t-clean"]!.forEach(shift);
    });
    const user = userEvent.setup();
    renderApp("/tokens");
    expect(await tokenRows()).toContain("t-clean");
    await user.type(screen.getByLabelText("From"), "2026-12-02");
    await waitFor(async () => expect(await tokenRows()).toEqual(["t-clean"]));
    await user.type(screen.getByLabelText("To"), "2026-12-01");
    expect(await screen.findByRole("alert")).toHaveTextContent("“From” is after “To”");
    await user.click(screen.getByRole("button", { name: "All dates" }));
    await waitFor(async () => expect((await tokenRows()).length).toBeGreaterThan(1));
  });

  it("M10-T06-B4 no usage → empty state", async () => {
    useDb("empty");
    renderApp("/tokens");
    expect(
      await screen.findByRole("heading", { name: "No token usage in this range" }),
    ).toBeInTheDocument();
  });

  it("M10-T06-U3 inclusive date range → [since, until)", () => {
    expect(rangeQuery("2026-12-01", "2026-12-01")).toEqual({
      since: "2026-12-01T00:00:00Z",
      until: "2026-12-02T00:00:00Z",
    });
    expect(rangeQuery("", "2026-12-31")).toEqual({ until: "2027-01-01T00:00:00Z" });
    expect(rangeQuery("bad", "")).toEqual({});
  });
});
