import { act, render, screen, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import {
  afterAll,
  afterEach,
  beforeAll,
  beforeEach,
  describe,
  expect,
  expectTypeOf,
  it,
  vi,
} from "vitest";
import { readFileSync } from "node:fs";
import { createApi } from "../api/client";
import type { FindingDetail, Overview, paths, StreamEvent, VerdictRequest } from "../api/types";
import { StatusDot } from "../components/StatusDot";
import { backoffDelay } from "../stream/context";
import { StreamProvider } from "../stream/StreamProvider";
import { useStream } from "../stream/useStream";
import { FakeEventSource, fakeFactory } from "../test/FakeEventSource";
import { renderApp, server, useDb } from "../test/render";
import {
  generateExamples,
  generateSchema,
  SCHEMA_OUT,
  EXAMPLES_OUT,
} from "../../scripts/gen-api.mjs";

beforeAll(() => server.listen({ onUnhandledFrame: "error" }));
afterEach(() => server.resetHandlers());
afterAll(() => server.close());
beforeEach(() => FakeEventSource.reset());

describe("M10-T01 scaffold, API client, mocks", () => {
  it("M10-T01-G1 app renders the shell with all nav items", async () => {
    useDb("examples");
    renderApp("/");
    const nav = screen.getByRole("navigation", { name: "Main" });
    const labels = within(nav)
      .getAllByRole("link")
      .map((a) => a.textContent);
    expect(labels).toEqual([
      "Overview",
      "Findings",
      "Sessions",
      "Endpoints",
      "Scans",
      "Tokens",
      "Demo",
    ]);
    expect(within(nav).getByRole("link", { name: "Overview" })).toHaveAttribute(
      "aria-current",
      "page",
    );
    expect(await screen.findByRole("heading", { name: "Overview", level: 1 })).toBeInTheDocument();
    expect(screen.getByRole("status", { name: /Live updates/ })).toBeInTheDocument();
  });

  it("M10-T01-G1b every nav target renders a page, never a blank screen", async () => {
    useDb("examples");
    for (const [path, heading] of [
      ["/sessions", "Sessions"],
      ["/endpoints", "Endpoints"],
      ["/scans", "Scans"],
      ["/tokens", "Tokens"],
      ["/demo", "Demo"],
      ["/findings", "Findings"],
    ] as const) {
      const { unmount } = renderApp(path);
      expect(await screen.findByRole("heading", { name: heading, level: 1 })).toBeInTheDocument();
      unmount();
    }
  });

  it("M10-T01-G2 generated client types are up to date with the spec and compile", async () => {
    // Drift: regenerating from core/api/openapi.yaml must give the committed files byte for byte.
    expect(await generateSchema()).toBe(readFileSync(SCHEMA_OUT, "utf8"));
    expect(generateExamples()).toBe(readFileSync(EXAMPLES_OUT, "utf8"));
    // Shape checks (compile-time; `npm test` also runs `tsc --noEmit` over the whole app).
    expectTypeOf<
      paths["/api/overview"]["get"]["responses"]["200"]["content"]["application/json"]
    >().toEqualTypeOf<Overview>();
    expectTypeOf<FindingDetail["evidence_payload"]>().toEqualTypeOf<
      import("../api/schema.gen").components["schemas"]["Payload"] | null | undefined
    >();
    expectTypeOf<VerdictRequest["verdict"]>().toEqualTypeOf<"confirmed" | "false_positive">();
    expectTypeOf<StreamEvent["type"]>().toEqualTypeOf<
      "finding.new" | "finding.updated" | "scan.progress" | "demo.step" | "heartbeat"
    >();
  });

  it("M10-T01-G2b typed client parses the spec's example responses", async () => {
    useDb("examples");
    const api = createApi({ baseUrl: "http://localhost" });
    const overview = await api.overview();
    expect(overview.events_captured).toBe(142);
    const page = await api.listFindings({ limit: 50 });
    expect(page.items[0]?.finding_id).toBe("fd_0001");
    const detail = await api.getFinding("fd_0001");
    expect(detail.text?.what_to_do).toMatch(/Rotate the key/);
  });

  it("M10-T01-B1 API unreachable shows the global banner and keeps the page rendered", async () => {
    server.resetHandlers(http.all("*/api/*", () => HttpResponse.error()));
    renderApp("/");
    expect(await screen.findByRole("alert")).toHaveTextContent("Telltale server not reachable");
    // No blank screen: shell, nav and the page's own error state are still there.
    expect(screen.getByRole("navigation", { name: "Main" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Overview", level: 1 })).toBeInTheDocument();
    expect(await screen.findByText(/server is not reachable/)).toBeInTheDocument();
  });

  it("M10-T01-B1b banner clears once the server comes back", async () => {
    server.resetHandlers(http.all("*/api/*", () => HttpResponse.error()));
    renderApp("/", { healthRetryMs: 50 });
    expect(await screen.findByRole("alert")).toHaveTextContent("Telltale server not reachable");
    useDb("examples");
    await vi.waitFor(() => expect(screen.queryByText(/Telltale server not reachable/)).toBeNull(), {
      timeout: 2000,
    });
  });

  it("M10-T01-B1c 5xx responses count as unreachable", async () => {
    server.resetHandlers(
      http.all("*/api/*", () => HttpResponse.json({ error: "bad_gateway" }, { status: 502 })),
    );
    renderApp("/");
    expect(await screen.findByRole("alert")).toHaveTextContent("Telltale server not reachable");
  });
});

describe("M10-T01 useStream", () => {
  function Probe({ onEvent }: { onEvent: (e: StreamEvent) => void }) {
    useStream(onEvent, ["finding.new"]);
    return <StatusDot />;
  }

  function renderStream(onEvent = vi.fn()) {
    render(
      <StreamProvider
        url="http://localhost/api/stream"
        createEventSource={fakeFactory}
        backoffMinMs={1000}
        backoffMaxMs={8000}
      >
        <Probe onEvent={onEvent} />
      </StreamProvider>,
    );
    return onEvent;
  }

  const dot = () => screen.getByRole("status");

  it("M10-T01-B2 SSE disconnect reconnects with backoff and shows the status dot", () => {
    vi.useFakeTimers();
    try {
      renderStream();
      expect(dot()).toHaveAttribute("data-stream-status", "connecting");
      act(() => FakeEventSource.latest().open());
      expect(dot()).toHaveAttribute("data-stream-status", "live");
      expect(dot()).toHaveAccessibleName("Live updates: Live");

      // Server drops: 1 s, 2 s, 4 s, 8 s, then capped at 8 s.
      const expected = [1000, 2000, 4000, 8000, 8000];
      for (const delay of expected) {
        const before = FakeEventSource.instances.length;
        act(() => FakeEventSource.latest().fail());
        expect(FakeEventSource.instances[before - 1]?.closed).toBe(true);
        expect(dot()).toHaveAttribute("data-stream-status", "reconnecting");
        expect(dot()).toHaveAccessibleName(
          `Live updates: Reconnecting (retry in ${delay / 1000}s)`,
        );
        act(() => vi.advanceTimersByTime(delay - 1));
        expect(FakeEventSource.instances.length).toBe(before); // not yet
        act(() => vi.advanceTimersByTime(1));
        expect(FakeEventSource.instances.length).toBe(before + 1); // reconnected
      }
      // A successful open resets the backoff.
      act(() => FakeEventSource.latest().open());
      expect(dot()).toHaveAttribute("data-stream-status", "live");
      const before = FakeEventSource.instances.length;
      act(() => FakeEventSource.latest().fail());
      act(() => vi.advanceTimersByTime(1000));
      expect(FakeEventSource.instances.length).toBe(before + 1);
    } finally {
      vi.useRealTimers();
    }
  });

  it("M10-T01-B2b reconnect resumes from the last seen seq; events reach subscribers", () => {
    vi.useFakeTimers();
    try {
      const onEvent = renderStream();
      const es = FakeEventSource.latest();
      act(() => es.open());
      act(() => es.emit("heartbeat", { type: "heartbeat", seq: 6 }));
      act(() =>
        es.emit("finding.new", { type: "finding.new", seq: 7, finding: { finding_id: "fd_x" } }),
      );
      expect(onEvent).toHaveBeenCalledTimes(1); // filtered to finding.new
      expect(onEvent.mock.calls[0]?.[0]).toMatchObject({ type: "finding.new", seq: 7 });
      act(() => es.emit("finding.new", "not json {"));
      act(() => es.fail());
      act(() => vi.advanceTimersByTime(1000));
      expect(FakeEventSource.latest().url).toBe("http://localhost/api/stream?last_event_id=7");
    } finally {
      vi.useRealTimers();
    }
  });

  it("M10-T01-B2c backoff math is exponential and capped", () => {
    expect([0, 1, 2, 3, 4, 10].map((a) => backoffDelay(a, 1000, 30000))).toEqual([
      1000, 2000, 4000, 8000, 16000, 30000,
    ]);
  });
});
