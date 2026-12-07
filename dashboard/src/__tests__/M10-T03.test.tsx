import { act, cleanup, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http } from "msw";
import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, it } from "vitest";
import type { FindingSummary } from "../api/types";
import { config } from "../config";
import { highlightSegments } from "../evidence";
import { toSummary } from "../mocks/handlers";
import { insertRanked, matchesQuery } from "../ranking";
import { FakeEventSource } from "../test/FakeEventSource";
import { renderApp, server, useDb } from "../test/render";

beforeAll(() => server.listen({ onUnhandledFrame: "error" }));
afterEach(() => server.resetHandlers());
afterAll(() => server.close());
beforeEach(() => FakeEventSource.reset());

/** Finding ids in the order the list renders them. */
async function renderedOrder(): Promise<string[]> {
  const table = await screen.findByRole("table", { name: "Findings, ranked" });
  return within(table)
    .getAllByRole("row")
    .slice(1)
    .map((r) => r.getAttribute("data-finding-id") ?? "");
}

function row(id: string): HTMLElement {
  const el = document.querySelector<HTMLElement>(`tr[data-finding-id="${id}"]`);
  if (!el) throw new Error(`no row for ${id}`);
  return el;
}

/** The highlighted text of a <mark>, without its screen-reader-only "Evidence: " prefix. */
function markedText(mark: HTMLElement): string {
  return Array.from(mark.childNodes)
    .filter((n) => n.nodeType === Node.TEXT_NODE)
    .map((n) => n.textContent)
    .join("");
}

function headerState(): HTMLElement {
  const header = screen.getByRole("article").querySelector("header") as HTMLElement;
  return within(header).getByTestId("state");
}

describe("M10-T03 findings list", () => {
  it("M10-T03-G1 list order matches API ranking", async () => {
    const db = useDb("demo");
    renderApp("/findings");
    expect(await renderedOrder()).toEqual(db.findings.map((f) => f.finding_id));
  });

  it("M10-T03-G1b list keeps the API order even when it disagrees with the client approximation", async () => {
    const db = useDb("demo", (d) => d.findings.reverse()); // lowest-ranked first
    renderApp("/findings");
    expect(await renderedOrder()).toEqual(db.findings.map((f) => f.finding_id));
  });

  it("M10-T03-G1c each row shows severity, sensor, endpoint, session, step, state, occurrences", async () => {
    useDb("examples");
    renderApp("/findings");
    await renderedOrder();
    const r = within(row("fd_0001"));
    expect(r.getByTestId("severity")).toHaveTextContent("High");
    expect(r.getByRole("link", { name: "Credential sent to a model" })).toHaveAttribute(
      "href",
      "/findings/fd_0001",
    );
    expect(r.getByText("Secret leak")).toBeInTheDocument();
    expect(r.getByText("support-agent › llm")).toBeInTheDocument();
    expect(r.getByRole("button", { name: "t-demo" })).toBeInTheDocument();
    expect(r.getByText("3")).toBeInTheDocument();
    expect(r.getByTestId("state")).toHaveTextContent("Needs review");
    expect(r.getByText("2×")).toBeInTheDocument();
  });

  it("M10-T03-G1d severity filter and search narrow the list via the API", async () => {
    const user = userEvent.setup();
    useDb("demo");
    renderApp("/findings");
    await renderedOrder();
    await user.selectOptions(screen.getByRole("combobox", { name: "Severity" }), "medium");
    await waitFor(async () => expect(await renderedOrder()).toEqual(["fd_0005", "fd_0006"]));

    await user.type(screen.getByRole("searchbox", { name: "Search" }), "assertion");
    await waitFor(async () => expect(await renderedOrder()).toEqual(["fd_0005"]));

    await user.type(screen.getByRole("searchbox", { name: "Search" }), " zzz-no-match");
    expect(
      await screen.findByRole("heading", { name: "No findings match these filters" }),
    ).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Clear filters" }));
    expect(await renderedOrder()).toHaveLength(6);
  });

  it("M10-T03-G1e clicking a session filters to that session's findings", async () => {
    const user = userEvent.setup();
    const db = useDb("demo");
    renderApp("/findings");
    await renderedOrder();
    const session = db.findings[0]!.session_id;
    await user.click(
      within(row(db.findings[0]!.finding_id)).getByRole("button", { name: session }),
    );
    const expected = db.findings.filter((f) => f.session_id === session).map((f) => f.finding_id);
    await waitFor(async () => expect(await renderedOrder()).toEqual(expected));
    expect(screen.getByRole("button", { name: "Clear session filter" })).toBeInTheDocument();
  });

  it("M10-T03-G4 live finding.new is inserted in rank order with a subtle highlight that fades", async () => {
    const saved = config.liveHighlightMs;
    config.liveHighlightMs = 50;
    try {
      const db = useDb("demo");
      renderApp("/findings");
      await renderedOrder();
      const live: FindingSummary = {
        ...toSummary(db.findings[0]!),
        finding_id: "fd_live",
        title: "Brand new leak",
        severity: "high",
        confidence: 1,
        created_at: "2026-12-02T00:00:00Z",
      };
      act(() => FakeEventSource.latest().open());
      act(() =>
        FakeEventSource.latest().emit("finding.new", {
          type: "finding.new",
          seq: 1,
          finding: live,
        }),
      );
      expect((await renderedOrder())[0]).toBe("fd_live");
      expect(row("fd_live")).toHaveAttribute("data-fresh", "true");
      expect(within(row("fd_live")).getByText("new")).toBeInTheDocument();
      expect(screen.getByText("7 findings, most important first")).toBeInTheDocument();
      await waitFor(() => expect(row("fd_live")).not.toHaveAttribute("data-fresh"));
      expect(within(row("fd_live")).queryByText("new")).toBeNull();
    } finally {
      config.liveHighlightMs = saved;
    }
  });

  it("M10-T03-G4b live finding.new that doesn't match the active filter is not inserted", async () => {
    const db = useDb("demo");
    renderApp("/findings?severity=medium");
    await waitFor(async () => expect(await renderedOrder()).toEqual(["fd_0005", "fd_0006"]));
    act(() => FakeEventSource.latest().open());
    act(() =>
      FakeEventSource.latest().emit("finding.new", {
        type: "finding.new",
        seq: 1,
        finding: { ...toSummary(db.findings[0]!), finding_id: "fd_live", severity: "high" },
      }),
    );
    expect(await renderedOrder()).toEqual(["fd_0005", "fd_0006"]);
  });
});

describe("M10-T03 finding detail", () => {
  it("M10-T03-G2 evidence highlight covers the exact offsets from the API", async () => {
    const db = useDb("examples");
    renderApp("/findings/fd_0001");
    const payload = await screen.findByTestId("payload-input");
    const marks = payload.querySelectorAll<HTMLElement>("mark");
    expect(marks).toHaveLength(1);
    const ev = db.findings[0]!.readings[0]!.evidence!;
    const input = db.findings[0]!.evidence_payload!.input_redacted!;
    const mark = marks[0]!;
    expect(mark).toHaveAttribute("data-start", String(ev.start));
    expect(mark).toHaveAttribute("data-end", String(ev.end));
    expect(markedText(mark)).toBe(Array.from(input).slice(ev.start, ev.end).join(""));
    expect(markedText(mark)).toBe(ev.excerpt);
    // Text around the highlight is untouched, so the whole payload reads exactly as stored.
    expect(payload.textContent?.replace("Evidence: ", "")).toBe(input);
  });

  it("M10-T03-G2b offsets are code points: astral characters before the span don't shift it", async () => {
    const input = "🔑🔑 key=[SECRET:aws_access_key:3fa1b2c9] then 😀 done";
    const excerpt = "key=[SECRET:aws_access_key:3fa1b2c9]";
    const start = Array.from(input).indexOf("k"); // 3 code points, but 5 UTF-16 units
    const end = start + Array.from(excerpt).length;
    useDb("examples", (db) => {
      const f = db.findings[0]!;
      f.evidence_payload!.input_redacted = input;
      f.readings[0]!.evidence = { field: "input", start, end, excerpt };
    });
    renderApp("/findings/fd_0001");
    const mark = (await screen.findByTestId("payload-input")).querySelector("mark")!;
    expect(input.slice(start, end)).not.toBe(excerpt); // a UTF-16 slice would be wrong
    expect(markedText(mark)).toBe(excerpt);
  });

  it("M10-T03-G2c detail explains what, why, where, what to do, with model version and linked spans", async () => {
    useDb("demo");
    renderApp("/findings/fd_0002");
    expect(
      await screen.findByRole("heading", {
        level: 1,
        name: "Instructions hidden in a fetched web page",
      }),
    ).toBeInTheDocument();
    const explanation = screen.getByRole("region", { name: "Explanation" });
    for (const term of ["What happened", "Why it's risky", "Where", "What to do"]) {
      expect(within(explanation).getByText(term, { selector: "dt" })).toBeInTheDocument();
    }
    expect(within(explanation).getByRole("link", { name: /Open session/ })).toBeInTheDocument();
    const linked = screen.getByRole("list", { name: "Linked spans" });
    const links = within(linked).getAllByRole("link");
    expect(links.length).toBeGreaterThan(0);
    expect(links[0]!.getAttribute("href")).toMatch(/^\/sessions\/[^?]+\?span=/);
    expect(screen.getByText(/model/, { selector: "p" })).toBeInTheDocument();
  });

  it("M10-T03-G3 verdict click updates state optimistically and persists", async () => {
    const user = userEvent.setup();
    const db = useDb("examples");
    let release!: () => void;
    const gate = new Promise<void>((r) => (release = r));
    // Hold the verdict request until we've checked the optimistic state, then fall through to
    // the mock API handler (returning nothing passes the request on).
    server.use(
      http.post("*/api/findings/:id/verdict", async () => {
        await gate;
      }),
    );
    renderApp("/findings/fd_0001");
    await screen.findByRole("heading", { level: 1, name: "Credential sent to a model" });
    expect(headerState()).toHaveTextContent("Needs review");

    await user.type(screen.getByRole("textbox", { name: /Note/ }), "real key, rotated");
    await user.click(screen.getByRole("button", { name: "Confirm" }));
    // Optimistic: flipped before the server has answered.
    expect(headerState()).toHaveTextContent("Confirmed");
    expect(db.findings[0]!.verdict).toBeFalsy();

    release();
    expect(await screen.findByText("Saved as confirmed.")).toHaveAttribute("role", "status");
    expect(db.findings[0]).toMatchObject({
      verdict: "confirmed",
      state: "confirmed",
      verdict_note: "real key, rotated",
    });

    // Persisted: a fresh load shows the saved verdict.
    cleanup();
    renderApp("/findings/fd_0001");
    await screen.findByRole("heading", { level: 1, name: "Credential sent to a model" });
    expect(headerState()).toHaveTextContent("Confirmed");
    expect(screen.getByText(/Marked/)).toHaveTextContent("Marked Confirmed by local");
    expect(screen.getByText("Note: real key, rotated")).toBeInTheDocument();
  });

  it("M10-T03-B1 verdict API returns 409 → UI shows 'already decided' and reverts", async () => {
    const user = userEvent.setup();
    const db = useDb("examples");
    renderApp("/findings/fd_0001");
    await screen.findByRole("heading", { level: 1, name: "Credential sent to a model" });
    // Someone else decides after the page loaded.
    Object.assign(db.findings[0]!, { verdict: "false_positive", state: "false_positive" });

    await user.click(screen.getByRole("button", { name: "Confirm" }));
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(/Already decided by someone else/);
    expect(alert).toHaveTextContent("Your change was not saved.");
    expect(headerState()).toHaveTextContent("Needs review"); // reverted
    expect(db.findings[0]!.verdict).toBe("false_positive"); // not overwritten

    await user.click(within(alert).getByRole("button", { name: "Show current verdict" }));
    await waitFor(() => expect(headerState()).toHaveTextContent("False positive"));
  });

  it("M10-T03-B1b other verdict failures revert and say the verdict was not saved", async () => {
    const user = userEvent.setup();
    useDb("examples");
    server.use(
      http.post("*/api/findings/:id/verdict", () =>
        Response.json({ error: "invalid", detail: "note too long" }, { status: 422 }),
      ),
    );
    renderApp("/findings/fd_0001");
    await screen.findByRole("heading", { level: 1, name: "Credential sent to a model" });
    await user.click(screen.getByRole("button", { name: "False positive" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Could not save the verdict: note too long",
    );
    expect(headerState()).toHaveTextContent("Needs review");
  });

  it("M10-T03-B2 finding with fallback flag shows a 'rule fallback' badge", async () => {
    const db = useDb("demo");
    const fallbackId = db.findings.find((f) => f.fallback)!.finding_id;
    const normalId = db.findings.find((f) => !f.fallback)!.finding_id;
    renderApp(`/findings/${fallbackId}`);
    const header = (await screen.findByRole("article")).querySelector("header") as HTMLElement;
    expect(await within(header).findByText("rule fallback")).toBeInTheDocument();

    cleanup();
    renderApp("/findings");
    await renderedOrder();
    expect(within(row(fallbackId)).getByText("rule fallback")).toBeInTheDocument();
    expect(within(row(normalId)).queryByText("rule fallback")).toBeNull();
  });

  it("M10-T03-B2b a finding without the fallback flag has no badge on its detail page", async () => {
    useDb("examples");
    renderApp("/findings/fd_0001");
    await screen.findByRole("heading", { level: 1, name: "Credential sent to a model" });
    expect(screen.queryByText("rule fallback")).toBeNull();
  });

  it("M10-T03-B3 unknown finding shows a clear not-found message", async () => {
    useDb("examples");
    renderApp("/findings/fd_nope");
    expect(await screen.findByText("This finding no longer exists.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "← All findings" })).toHaveAttribute(
      "href",
      "/findings",
    );
  });
});

describe("M10-T03 helpers", () => {
  it("M10-T03-U1 highlightSegments slices by code point and keeps all text", () => {
    const text = "a😀b[SECRET]c";
    const segs = highlightSegments(text, [{ start: 3, end: 11 }]);
    expect(segs.map((s) => [s.text, s.highlight])).toEqual([
      ["a😀b", false],
      ["[SECRET]", true],
      ["c", false],
    ]);
    expect(segs.map((s) => s.text).join("")).toBe(text);
  });

  it("M10-T03-U2 highlightSegments merges overlaps and clamps bad ranges", () => {
    const segs = highlightSegments("0123456789", [
      { start: 5, end: 8 },
      { start: 2, end: 6 },
      { start: 9, end: 99 },
      { start: 4, end: 4 },
      { start: -3, end: 1 },
    ]);
    expect(segs.map((s) => [s.text, s.highlight])).toEqual([
      ["0", true],
      ["1", false],
      ["234567", true],
      ["8", false],
      ["9", true],
    ]);
    expect(highlightSegments("", [{ start: 0, end: 3 }])).toEqual([
      { text: "", highlight: false, start: 0, end: 0 },
    ]);
  });

  it("M10-T03-U3 insertRanked places by severity × confidence, then newest", () => {
    const f = (id: string, severity: FindingSummary["severity"], confidence: number, at: string) =>
      ({ finding_id: id, severity, confidence, created_at: at }) as FindingSummary;
    const items = [
      f("a", "high", 0.9, "2026-01-01"),
      f("b", "medium", 0.9, "2026-01-01"),
      f("c", "low", 0.5, "2026-01-01"),
    ];
    const ids = (xs: FindingSummary[]) => xs.map((x) => x.finding_id);
    expect(ids(insertRanked(items, f("n", "high", 1, "2026-01-02")))).toEqual(["n", "a", "b", "c"]);
    expect(ids(insertRanked(items, f("n", "medium", 0.9, "2026-01-02")))).toEqual([
      "a",
      "n",
      "b",
      "c",
    ]);
    expect(ids(insertRanked(items, f("n", "info", 0.1, "2026-01-02")))).toEqual([
      "a",
      "b",
      "c",
      "n",
    ]);
  });

  it("M10-T03-U4 matchesQuery applies state, severity, sensor, session and text filters", () => {
    const f = {
      finding_id: "x",
      severity: "high",
      state: "needs_review",
      sensor: "secret_leak",
      session_id: "s1",
      title: "Credential sent",
      label: "secret.aws",
    } as FindingSummary;
    expect(matchesQuery(f, {})).toBe(true);
    expect(matchesQuery(f, { severity: "high", sensor: "secret_leak", session: "s1" })).toBe(true);
    expect(matchesQuery(f, { severity: "low" })).toBe(false);
    expect(matchesQuery(f, { state: "confirmed" })).toBe(false);
    expect(matchesQuery(f, { q: "CREDENTIAL" })).toBe(true);
    expect(matchesQuery(f, { q: "nothing" })).toBe(false);
  });
});
