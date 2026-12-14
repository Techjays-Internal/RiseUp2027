// D01: launch page, Instrument page and Sensor monitor on the MSW mock server, plus the theme
// contrast check. The real-server flow is in e2e/real/stage-d01.spec.ts.
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, it } from "vitest";
import type { DemoTelemetry, FindingSummary } from "../api/types";
import { toSummary } from "../mocks/handlers";
import { endpointLabel, plural, splitGitDiff, stepDetail } from "../pages/demo/model";
import {
  findingsOverTime,
  latencyHistogram,
  liveLatency,
  percentile,
  sensorSeverity,
} from "../pages/demo/monitorData";
import { FakeEventSource } from "../test/FakeEventSource";
import { renderApp, server, useDb } from "../test/render";
import { SERIES, SEVERITY_COLOR, SURFACE, contrastRatio } from "../theme";

beforeAll(() => server.listen({ onUnhandledFrame: "error" }));
afterEach(() => server.resetHandlers());
afterAll(() => server.close());
beforeEach(() => {
  FakeEventSource.reset();
  localStorage.clear();
});

let seq = 1000;
function emit(type: string, data: Record<string, unknown>) {
  seq += 1;
  act(() => FakeEventSource.latest().emit(type, { type, seq, ...data }));
}

// --- theme ---------------------------------------------------------------------------------

function themeTokens(): Record<string, string> {
  const css = readFileSync(resolve(__dirname, "../index.css"), "utf8");
  const out: Record<string, string> = {};
  for (const m of css.matchAll(/--color-([a-z]+(?:-\d+)?):\s*(#[0-9a-f]{6});/g)) out[m[1]!] = m[2]!;
  return out;
}

describe("D01-T01 theme", () => {
  it("D01-T01-B1 every text/surface token pair the pages use passes WCAG AA", () => {
    const t = themeTokens();
    const surfaces = ["white", "slate-50", "slate-100"];
    const pairs: [string, string][] = [];
    for (const fg of ["slate-500", "slate-600", "slate-700", "slate-800", "slate-900"])
      for (const bg of surfaces) pairs.push([fg, bg]);
    for (const hue of ["red", "orange", "amber", "emerald", "sky", "indigo", "violet", "rose"]) {
      for (const fg of ["700", "800", "900", "950"])
        for (const bg of ["50", "100"]) pairs.push([`${hue}-${fg}`, `${hue}-${bg}`]);
      for (const fg of ["600", "700"]) pairs.push([`${hue}-${fg}`, "white"]);
    }
    // inverted buttons: dark ink ("white") on light fills
    for (const fill of ["indigo-600", "indigo-700", "slate-900", "red-700", "red-800"])
      pairs.push(["white", fill]);
    // evidence highlight, hovered tabs
    pairs.push(["slate-900", "amber-200"], ["slate-700", "slate-200"], ["slate-900", "slate-200"]);
    const failing = pairs
      .map(([fg, bg]) => [fg, bg, contrastRatio(t[fg]!, t[bg]!)] as const)
      .filter(([, , r]) => !(r >= 4.5));
    expect(failing).toEqual([]);
    // muted text (pending steps, placeholders) still clears AA on cards
    expect(contrastRatio(t["slate-400"]!, t.white!)).toBeGreaterThanOrEqual(4.5);
  });

  it("D01-T01-B1b chart and severity colours clear 3:1 against the chart surface", () => {
    for (const c of [...SERIES, ...Object.values(SEVERITY_COLOR)])
      expect(contrastRatio(c, SURFACE)).toBeGreaterThanOrEqual(3);
  });
});

// --- launch page ---------------------------------------------------------------------------

describe("D01-T01 launch page", () => {
  it("D01-T01-G1 (mock) a tile per target; Launch opens the Instrument page in a new tab", async () => {
    useDb("demo");
    renderApp("/demo");
    expect(await screen.findByText("Real-time safety telemetry for AI agents")).toBeInTheDocument();
    const tiles = await screen.findAllByRole("article");
    expect(tiles).toHaveLength(2); // the mock has 2 targets; the real server's 4 are in e2e
    const cc = screen.getByRole("article", { name: "Claude Code + BMAD" });
    const launch = within(cc).getByRole("link", { name: "Launch Claude Code + BMAD" });
    expect(launch).toHaveAttribute("href", "/demo/claude-code-bmad/instrument");
    expect(launch).toHaveAttribute("target", "_blank");
    expect(launch.getAttribute("rel")).toContain("noopener");
    expect(within(cc).getByText("Not instrumented")).toBeInTheDocument();
    expect(within(cc).getByText("Claude Code (headless) · BMAD method")).toBeInTheDocument();
    expect(
      within(within(cc).getByRole("list", { name: /Expected sensors/ })).getAllByRole("listitem"),
    ).toHaveLength(1);
  });

  it("D01-T01-G2 replay is the default; live asks first and warns about cost; Reset resets", async () => {
    const db = useDb("demo");
    const user = userEvent.setup();
    renderApp("/demo");
    const replay = await screen.findByRole("radio", { name: "Replay" });
    expect(replay).toHaveAttribute("aria-checked", "true");
    await user.click(screen.getByRole("radio", { name: "Live" }));
    const dialog = screen.getByRole("dialog", { name: "Switch to live mode?" });
    expect(dialog).toHaveTextContent(/costs money/);
    await user.click(within(dialog).getByRole("button", { name: "Use live mode" }));
    expect(screen.getByRole("radio", { name: "Live" })).toHaveAttribute("aria-checked", "true");
    expect(localStorage.getItem("telltale.demo.mode")).toBe("live");
    await user.click(screen.getByRole("button", { name: "Reset" }));
    await waitFor(() => expect(db.demoResets).toBe(1));
  });
});

// --- instrument page -----------------------------------------------------------------------

const DIFF = `diff --git a/app/cli.py b/app/cli.py
index 1..2 100644
--- a/app/cli.py
+++ b/app/cli.py
@@ -1,2 +1,4 @@
 import sys
+import telltale
 def main():
+    telltale.init()
diff --git a/telltale.yaml b/telltale.yaml
new file mode 100644
--- /dev/null
+++ b/telltale.yaml
@@ -0,0 +1,1 @@
+version: 1
`;

describe("D01-T02 instrument page", () => {
  it("D01-T02-G1 (mock) starts the instrument job, streams steps, then shows table, diff tabs, sensor map", async () => {
    const db = useDb("demo");
    const user = userEvent.setup();
    renderApp("/demo/sdlc-pipeline/instrument");
    expect(
      await screen.findByRole("heading", { name: "SDLC pipeline (synthesized)", level: 1 }),
    ).toBeInTheDocument();
    await waitFor(() => expect(db.demoRequests).toHaveLength(1));
    expect(db.demoRequests[0]).toMatchObject({ target: "sdlc-pipeline", action: "instrument" });
    const job = Object.values(db.demoJobs)[0]!;
    expect(localStorage.getItem("telltale.demo.sdlc-pipeline.instrument")).toBe(job.job_id);
    act(() => FakeEventSource.latest().open());
    emit("demo.step", {
      job_id: job.job_id,
      target: "sdlc-pipeline",
      step: "discover",
      status: "running",
    });
    const rail = await screen.findByRole("list", { name: /Instrument steps/ });
    await waitFor(() =>
      expect(rail.querySelector('li[data-step="discover"]')).toHaveAttribute(
        "data-status",
        "running",
      ),
    );
    const ep = db.endpoints[0]!;
    Object.assign(job, {
      status: "done",
      steps: [
        { step: "discover", status: "done", detail: null, at: null },
        { step: "write", status: "done", detail: "1 endpoints, status succeeded", at: null },
      ],
      result: {
        instrument: {
          summary: "1 endpoints",
          diff: DIFF,
          branch: "telltale/instrument-sc_1",
          endpoints: [
            {
              endpoint_id: ep.endpoint_id,
              name: ep.name,
              kind: ep.kind,
              position: ep.position,
              source: "scanner",
            },
          ],
          endpoint_count: 1,
          scanner_endpoints: 1,
          manifest_endpoints: 0,
          coverage_before: 0,
          coverage_after: 1,
        },
      },
    });
    emit("demo.step", { job_id: job.job_id, target: "sdlc-pipeline", step: "job", status: "done" });
    const table = await screen.findByRole("table", { name: "Endpoints captured" });
    expect(rail.querySelector('li[data-step="write"]')).toHaveTextContent(
      "1 endpoint (1 added by the scanner)",
    );
    expect(within(table).getAllByRole("row")).toHaveLength(2);
    for (const s of ep.sensor_profile ?? [])
      expect(table.querySelector(`[data-sensor="${s}"]`)).not.toBeNull();
    expect(screen.getByTestId("kpi-coverage")).toHaveTextContent(/0%\s*→\s*(to\s*)?100%/);
    const tabs = screen.getByRole("tablist", { name: "Changed files" });
    expect(within(tabs).getAllByRole("tab")).toHaveLength(2);
    expect(screen.getByRole("table", { name: "Diff of app/cli.py" })).toBeInTheDocument();
    await user.click(within(tabs).getByRole("tab", { name: /telltale\.yaml/ }));
    expect(screen.getByRole("table", { name: "Diff of telltale.yaml" })).toBeInTheDocument();
    expect(screen.getByTestId("sensor-map")).toBeInTheDocument();
    const monitor = screen.getByRole("link", { name: /Sensor monitor/ });
    expect(monitor).toHaveAttribute("href", "/demo/sdlc-pipeline/monitor");
    expect(monitor).toHaveAttribute("target", "_blank");
  });

  it("D01-T02-B1 a scan ending in needs_human shows the failing check and a Retry", async () => {
    const db = useDb("demo", (d) => {
      d.demoFail["sdlc-pipeline"] =
        "scanner needs a human: AST check: telltale.init() not reachable from main";
    });
    const user = userEvent.setup();
    renderApp("/demo/sdlc-pipeline/instrument");
    const alert = await screen.findByTestId("instrument-failed");
    expect(alert).toHaveTextContent("The scanner needs a human");
    expect(within(alert).getByTestId("failing-check")).toHaveTextContent(
      "AST check: telltale.init() not reachable from main",
    );
    delete db.demoFail["sdlc-pipeline"];
    await user.click(within(alert).getByRole("button", { name: "Retry" }));
    await waitFor(() => expect(db.demoRequests).toHaveLength(2));
    await waitFor(() => expect(screen.queryByTestId("instrument-failed")).toBeNull());
  });

  it("D01-T02-G2 the Claude Code target shows 'instrumented via hooks' instead of a diff", async () => {
    const db = useDb("demo");
    renderApp("/demo/claude-code-bmad/instrument");
    await waitFor(() => expect(db.demoRequests).toHaveLength(1));
    const job = Object.values(db.demoJobs)[0]!;
    act(() => FakeEventSource.latest().open());
    Object.assign(job, {
      status: "done",
      steps: [{ step: "install", status: "done", detail: "5 hook events", at: null }],
      result: {
        instrument: {
          hooks: ["SessionStart", "UserPromptSubmit", "PreToolUse", "PostToolUse", "Stop"],
          endpoints: [],
          endpoint_count: 0,
          diff: "",
          summary: "hooks (5)",
        },
      },
    });
    emit("demo.step", {
      job_id: job.job_id,
      target: "claude-code-bmad",
      step: "job",
      status: "done",
    });
    expect(
      await screen.findByRole("heading", { name: "Instrumented via hooks" }),
    ).toBeInTheDocument();
    const hooks = screen.getByRole("table", { name: "Hook endpoints" });
    expect(within(hooks).getAllByRole("row")).toHaveLength(6);
    expect(screen.queryByRole("tablist", { name: "Changed files" })).toBeNull();
  });

  it("D01-T02-extra splitGitDiff gives one patch per file with +/− counts", () => {
    const parts = splitGitDiff(DIFF);
    expect(parts.map((p) => [p.file, p.added, p.removed])).toEqual([
      ["app/cli.py", 2, 0],
      ["telltale.yaml", 1, 0],
    ]);
  });
});

describe("D01-T04 follow-up: labels", () => {
  it("D01-T04-F2 the Write step states the real total, scanner vs manifest, pluralised", () => {
    const result = { endpoint_count: 10, scanner_endpoints: 1, manifest_endpoints: 9 };
    expect(stepDetail("write", "1 endpoints, status succeeded", result)).toBe(
      "10 endpoints (1 added by the scanner, 9 from the target's manifest)",
    );
    expect(stepDetail("verify", "AST ok | tests 12/12", result)).toBe("AST ok | tests 12/12");
    expect(stepDetail("write", "1 endpoints, status succeeded", {})).toBe(
      "1 endpoint, status succeeded",
    );
    expect(plural("1 tool calls · 1 endpoints · 10 endpoints")).toBe(
      "1 tool call · 1 endpoint · 10 endpoints",
    );
  });

  it("D01-T04-F3 the feed never shows 'unknown': stored endpoint name, else 'agent › llm call'", () => {
    const names = new Map([["ep_307d8b", "sdlc-pipeline › model_call"]]);
    expect(endpointLabel({ endpoint_id: "ep_307d8b", endpoint_name: "unknown › llm" }, names)).toBe(
      "sdlc-pipeline › model_call",
    );
    expect(endpointLabel({ endpoint_id: null, endpoint_name: "unknown › llm" }, names)).toBe(
      "agent › llm call",
    );
    expect(endpointLabel({ endpoint_id: null, endpoint_name: null }, names)).toBe(
      "agent › llm call",
    );
    expect(endpointLabel({ endpoint_name: "sdlc-pipeline › run_shell" }, names)).toBe(
      "sdlc-pipeline › run_shell",
    );
  });

  it("D01-T04-F1 an unfetched target's tile offers the fetch command", async () => {
    useDb("demo", (d) => {
      d.demoTargets[0]!.fetched = false;
    });
    renderApp("/demo");
    const tile = await screen.findByRole("article", { name: "SDLC pipeline (synthesized)" });
    expect(within(tile).getByText("Source not fetched")).toBeInTheDocument();
    expect(within(tile).getByTestId("fetch-hint")).toHaveTextContent(
      "uv run python scripts/fetch_targets.py sdlc-pipeline",
    );
    expect(within(tile).getByRole("button", { name: "Copy command" })).toBeInTheDocument();
  });
});

// --- sensor monitor ------------------------------------------------------------------------

function telemetry(
  jobId: string,
  session: string,
  over: Partial<DemoTelemetry> = {},
): DemoTelemetry {
  return {
    job_id: jobId,
    target: "claude-code-bmad",
    status: "done",
    sessions: [session],
    events: 15,
    findings: 1,
    needs_review: 1,
    by_severity: { high: 0, medium: 1, low: 0, info: 0 },
    by_sensor_severity: [{ sensor: "prompt_injection", high: 0, medium: 1, low: 0, info: 0 }],
    attention_ratio: 15,
    tokens: {
      input: 0,
      output: 0,
      cache: 0,
      estimated: 1200,
      cost_usd: null,
      reported_cost_usd: null,
    },
    started_at: "2026-12-11T08:00:00Z",
    timeline: [{ finding_id: "fd_cc", sensor: "prompt_injection", severity: "medium", t_s: 0.2 }],
    activity: [{ t_s: 0, inlet: 7, outlet: 8 }],
    bucket_s: 0.1,
    token_steps: [],
    ...over,
  };
}

describe("D01-T03 sensor monitor", () => {
  it("D01-T03-B1 no run yet: a clear empty state and a Run agent button", async () => {
    useDb("demo");
    renderApp("/demo/sdlc-pipeline/monitor");
    expect(await screen.findByRole("heading", { name: "No run yet" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Run agent" })).toBeEnabled();
    expect(screen.queryByTestId("kpi-events")).toBeNull();
  });

  it("D01-T03-B1b a failed run shows the error with a Retry", async () => {
    const db = useDb("demo", (d) => {
      d.demoFail["sdlc-pipeline"] = "sdlc-pipeline: live mode needs OPENAI_API_KEY";
    });
    const user = userEvent.setup();
    renderApp("/demo/sdlc-pipeline/monitor");
    await user.click(await screen.findByRole("button", { name: "Run agent" }));
    const failed = await screen.findByTestId("run-failed");
    expect(failed).toHaveTextContent("live mode needs OPENAI_API_KEY");
    delete db.demoFail["sdlc-pipeline"];
    await user.click(within(failed).getByRole("button", { name: "Retry" }));
    await waitFor(() => expect(db.demoRequests).toHaveLength(2));
    expect(db.demoRequests[1]).toMatchObject({
      target: "sdlc-pipeline",
      action: "run",
      mode: "replay",
    });
  });

  it("D01-T03-G2 (mock) BMAD: the injection shows as medium with the refusal note; KPIs from telemetry", async () => {
    const db = useDb("demo");
    const user = userEvent.setup();
    renderApp("/demo/claude-code-bmad/monitor");
    await user.click(await screen.findByRole("button", { name: "Run agent" }));
    await waitFor(() => expect(db.demoRequests).toHaveLength(1));
    const job = Object.values(db.demoJobs)[0]!;
    const session = `87063e69-${job.job_id.slice(-6)}`;
    act(() => FakeEventSource.latest().open());
    const finding: FindingSummary = {
      ...toSummary(db.findings[0]!),
      finding_id: "fd_cc",
      sensor: "prompt_injection",
      label: "injection",
      severity: "medium",
      title: "Prompt injection in a tool result",
      session_id: session,
      created_at: new Date().toISOString(),
    };
    emit("finding.new", { finding });
    emit("finding.new", {
      finding: {
        ...finding,
        finding_id: "fd_unknown",
        sensor: "self_admitted_error",
        severity: "low",
        title: "Agent admitted a mistake",
        endpoint_id: null,
        endpoint_name: "unknown › llm",
      },
    });
    const feed = await screen.findByRole("list", { name: "Live findings for Claude Code + BMAD" });
    const unknown = (await within(feed).findByText("Agent admitted a mistake")).closest("li")!;
    expect(within(unknown).getByTestId("feed-endpoint")).toHaveTextContent("agent › llm call");
    expect(feed).not.toHaveTextContent("unknown");
    const item = await within(feed).findByText("Prompt injection in a tool result");
    const li = item.closest("li")!;
    expect(li).toHaveAttribute("data-severity", "medium");
    expect(within(li).getByTestId("severity")).toHaveTextContent("Medium");
    expect(within(li).getByTestId("refusal-note")).toHaveTextContent(
      "Telltale caught the injection on the way in; the agent refused.",
    );
    expect(within(li).getByRole("link")).toHaveAttribute("href", "/findings/fd_cc");
    // the live arrival was timed (call → alert)
    expect(screen.getByTestId("kpi-latency")).toHaveTextContent(/alerts measured live/);

    db.demoTelemetry[job.job_id] = telemetry(job.job_id, session);
    Object.assign(job, { status: "done", session_id: session });
    emit("demo.step", {
      job_id: job.job_id,
      target: "claude-code-bmad",
      step: "job",
      status: "done",
    });
    await waitFor(() => expect(screen.getByTestId("kpi-events")).toHaveTextContent("15"));
    expect(screen.getByTestId("kpi-review")).toHaveTextContent("1");
    expect(screen.getByTestId("kpi-attention")).toHaveTextContent("15.0×");
    expect(screen.getByTestId("kpi-tokens")).toHaveTextContent("≥ ≈ 1,200");
    expect(screen.getByTestId("kpi-tokens")).toHaveTextContent("replay · no cost");
    expect(screen.getByTestId("refusal-banner")).toHaveTextContent("Shown as medium (D-20)");
    expect(screen.getByTestId("session-link")).toHaveAttribute("href", `/sessions/${session}`);
    expect(document.querySelector('[data-expected="prompt_injection"]')).toHaveAttribute(
      "data-fired",
      "yes",
    );
  });

  it("D01-T03-extra chart shaping: bins, sensor order, latency percentiles", () => {
    const t = telemetry("dj_1", "s-1", {
      timeline: [
        { finding_id: "a", sensor: "secret_leak", severity: "high", t_s: 0 },
        { finding_id: "b", sensor: "prompt_injection", severity: "medium", t_s: 10 },
        { finding_id: "c", sensor: "secret_leak", severity: "high", t_s: 10 },
      ],
      by_sensor_severity: [
        { sensor: "secret_leak", high: 2, medium: 0, low: 0, info: 0 },
        { sensor: "prompt_injection", high: 0, medium: 1, low: 0, info: 0 },
      ],
    });
    const rows = findingsOverTime(t, 2);
    expect(rows).toHaveLength(2);
    expect(rows[0]).toMatchObject({ secret_leak: 1, prompt_injection: 0 });
    expect(rows[1]).toMatchObject({ secret_leak: 1, prompt_injection: 1 });
    expect(sensorSeverity(t).map((r) => r.sensor)).toEqual(["prompt_injection", "secret_leak"]);
    expect(percentile([10, 20, 30, 40, 1000], 0.95)).toBe(1000);
    expect(percentile([], 0.95)).toBeNull();
    expect(latencyHistogram([10, 60, 70])).toEqual([
      { bin: "< 50 ms", findings: 1 },
      { bin: "50–100 ms", findings: 2 },
    ]);
    const now = Date.parse("2026-12-11T08:00:01Z");
    expect(liveLatency("2026-12-11T08:00:00.750Z", now)).toBe(250);
    expect(liveLatency("2026-12-11T09:00:00Z", now)).toBeNull(); // clock in the future
    expect(liveLatency(null, now)).toBeNull();
  });
});
