import { act, screen, within } from "@testing-library/react";
import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, it } from "vitest";
import { FakeEventSource } from "../test/FakeEventSource";
import { renderApp, server, useDb } from "../test/render";

beforeAll(() => server.listen({ onUnhandledFrame: "error" }));
afterEach(() => server.resetHandlers());
afterAll(() => server.close());
beforeEach(() => FakeEventSource.reset());

function tile(label: string) {
  const term = screen.getByText(label, { selector: "dt" });
  return term.parentElement as HTMLElement;
}

describe("M10-T02 overview page", () => {
  it("M10-T02-G1 tiles show values from the mocked /api/overview", async () => {
    useDb("examples"); // the spec's example: 142 events, 6 need review, coverage 0.94 …
    renderApp("/");
    expect(await screen.findByTestId("attention-line")).toHaveTextContent(
      "142 events → reduced to 6 need review",
    );
    expect(within(tile("Coverage")).getByText("94%")).toBeInTheDocument();
    expect(within(tile("Events captured")).getByText("142")).toBeInTheDocument();
    expect(within(tile("Needing review")).getByText("6")).toBeInTheDocument();
    expect(within(tile("Tokens")).getByText("41,882")).toBeInTheDocument(); // 39,672 + 2,210 + 0
    expect(within(tile("Tokens")).getByText("39,672 in · 2,210 out")).toBeInTheDocument();
    expect(within(tile("Cost")).getByText("$0.21")).toBeInTheDocument();

    // Findings by sensor: chart + accessible table with the API's counts.
    const table = screen.getByRole("table", { name: "Findings by sensor" });
    const rows = within(table)
      .getAllByRole("row")
      .slice(1)
      .map((r) => r.textContent);
    expect(rows).toEqual(["Secret leak1", "Destructive command1", "Loop detector1"]);

    // Newest high-severity findings link to their detail page.
    const newest = screen.getByRole("region", { name: "Newest high-severity findings" });
    const link = await within(newest).findByRole("link", { name: /Credential sent to a model/ });
    expect(link).toHaveAttribute("href", "/findings/fd_0001");
  });

  it("M10-T02-G1b attention line uses thousands separators (1,240 events → 6 need review)", async () => {
    useDb("demo");
    renderApp("/");
    expect(await screen.findByTestId("attention-line")).toHaveTextContent(
      "1,240 events → reduced to 6 need review",
    );
  });

  it("M10-T02-G1c newest high-severity list is newest first and refreshes on finding.new", async () => {
    const db = useDb("demo");
    renderApp("/");
    const newest = await screen.findByRole("region", { name: "Newest high-severity findings" });
    const titles = async () =>
      (await within(newest).findAllByRole("link")).map((a) => a.textContent ?? "");
    const first = await titles();
    expect(first[0]).toMatch(/Agent admitted it broke something/); // 09:31, newest high
    expect(first.at(-1)).toMatch(/Credential sent to a model/); // 09:00, oldest high

    const added = {
      ...db.findings[1]!,
      finding_id: "fd_9",
      title: "Brand new leak",
      created_at: "2026-12-02T00:00:00Z",
    };
    db.findings.push(added);
    db.overview.needs_review = 7;
    act(() => FakeEventSource.latest().open());
    act(() =>
      FakeEventSource.latest().emit("finding.new", { type: "finding.new", seq: 1, finding: added }),
    );
    expect(await within(newest).findByRole("link", { name: /Brand new leak/ })).toBeInTheDocument();
    expect(await screen.findByText("7 need review")).toBeInTheDocument();
  });

  it("M10-T02-B1 zero data shows a friendly empty state, not zeros with broken charts", async () => {
    useDb("empty");
    renderApp("/");
    expect(
      await screen.findByRole("heading", { name: "No agent activity yet" }),
    ).toBeInTheDocument();
    // The empty state itself (inside <main>, not the nav) points to the Demo page.
    const demoLink = within(screen.getByRole("main")).getByRole("link", { name: "Demo" });
    expect(demoLink).toHaveAttribute("href", "/demo");
    expect(screen.queryByText("Events captured", { selector: "dt" })).toBeNull();
    expect(screen.queryByTestId("attention-line")).toBeNull();
    expect(screen.queryByRole("table", { name: "Findings by sensor" })).toBeNull();
    expect(document.querySelector(".recharts-wrapper")).toBeNull();
  });

  it("M10-T02-B1b events but no findings: tiles shown, chart replaced by a clear message", async () => {
    useDb("examples", (db) => {
      db.overview.needs_review = 0;
      db.overview.findings_open = 0;
      db.overview.findings_by_sensor = {};
      db.findings = [];
    });
    renderApp("/");
    expect(await screen.findByTestId("attention-line")).toHaveTextContent(
      "142 events → reduced to nothing needs review",
    );
    expect(screen.getByText(/no sensor has raised a finding/)).toBeInTheDocument();
    expect(screen.queryByRole("table", { name: "Findings by sensor" })).toBeNull();
    expect(await screen.findByText("No high-severity findings.")).toBeInTheDocument();
  });

  it("M10-T02-B1c coverage unknown (no scan yet) shows a dash, not 0%", async () => {
    useDb("examples", (db) => {
      db.overview.coverage = null;
    });
    renderApp("/");
    await screen.findByTestId("attention-line");
    expect(within(tile("Coverage")).getByText("—")).toBeInTheDocument();
    expect(within(tile("Coverage")).getByText("no scan yet")).toBeInTheDocument();
  });
});
