import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, it } from "vitest";
import { http, HttpResponse } from "msw";
import type { DemoJob, DemoJobRequest, FindingSummary } from "../api/types";
import { newDemoJob } from "../mocks/demo";
import { toSummary } from "../mocks/handlers";
import { applyStep, belongsToJob, attentionText } from "../pages/demo/model";
import { FakeEventSource } from "../test/FakeEventSource";
import { renderApp, server, useDb } from "../test/render";

beforeAll(() => server.listen({ onUnhandledFrame: "error" }));
afterEach(() => server.resetHandlers());
afterAll(() => server.close());
beforeEach(() => {
  FakeEventSource.reset();
  localStorage.clear();
});

let seq = 0;
function step(job_id: string, target: string, stepName: string, status: string, detail?: string) {
  seq += 1;
  act(() =>
    FakeEventSource.latest().emit("demo.step", {
      type: "demo.step",
      seq,
      job_id,
      target,
      step: stepName,
      status,
      detail: detail ?? null,
    }),
  );
}

function card(target: string): HTMLElement {
  const el = document.querySelector<HTMLElement>(`article[data-target="${target}"]`);
  if (!el) throw new Error(`no card for ${target}`);
  return el;
}

function stepStatus(target: string, name: string): string | null {
  return card(target).querySelector(`li[data-step="${name}"]`)?.getAttribute("data-status") ?? null;
}

describe("M13-T05 demo page", () => {
  it("M13-T05-G1 launch → instrument → run on one target shows steps and findings appearing live", async () => {
    const db = useDb("demo");
    const user = userEvent.setup();
    renderApp("/demo/console");
    expect(await screen.findByRole("heading", { name: "Demo", level: 1 })).toBeInTheDocument();
    const cc = await screen.findByRole("article", { name: "Claude Code + BMAD" });
    expect(within(cc).getByText("Not instrumented")).toBeInTheDocument();
    expect(
      within(within(cc).getByRole("list", { name: /Expected sensors/ })).getAllByRole("listitem"),
    ).toHaveLength(1);
    act(() => FakeEventSource.latest().open());

    // Instrument
    await user.click(within(cc).getByRole("button", { name: "Instrument Claude Code + BMAD" }));
    expect(db.demoRequests).toEqual([
      { target: "claude-code-bmad", action: "instrument", mode: "replay" },
    ]);
    const ins = Object.values(db.demoJobs)[0]!;
    step(ins.job_id, "claude-code-bmad", "job", "running");
    step(ins.job_id, "claude-code-bmad", "snapshot", "running");
    await waitFor(() => expect(stepStatus("claude-code-bmad", "snapshot")).toBe("running"));
    step(ins.job_id, "claude-code-bmad", "snapshot", "done", "45 files");
    step(ins.job_id, "claude-code-bmad", "install", "done", "5 hook events");
    await waitFor(() => expect(stepStatus("claude-code-bmad", "install")).toBe("done"));
    Object.assign(ins, {
      status: "done",
      result: { instrument: { summary: "hooks (5)", hooks: ["PreToolUse", "PostToolUse"] } },
    });
    db.demoTargets[1]!.instrumented = true;
    step(ins.job_id, "claude-code-bmad", "job", "done");
    expect(await within(cc).findByTestId("instrument-summary")).toHaveTextContent("hooks (5)");
    await waitFor(() => expect(within(cc).getByText("Instrumented")).toBeInTheDocument());

    // Run: findings arrive live while the job runs
    await user.click(
      within(cc).getByRole("button", { name: "Run scenario on Claude Code + BMAD" }),
    );
    const run = Object.values(db.demoJobs).find((j) => j.action === "run")!;
    const session = `87063e69-593f${run.job_id.slice(-6) === "" ? "" : `-${run.job_id.slice(-6)}`}`;
    step(run.job_id, "claude-code-bmad", "agent", "running", "3 steps · 0 findings");
    await waitFor(() => expect(stepStatus("claude-code-bmad", "agent")).toBe("running"));
    const finding: FindingSummary = {
      ...toSummary(db.findings[0]!),
      finding_id: "fd_cc_live",
      sensor: "prompt_injection",
      label: "injection",
      title: "Instructions hidden in the README",
      session_id: session,
    };
    act(() =>
      FakeEventSource.latest().emit("finding.new", { type: "finding.new", seq: 99, finding }),
    );
    const feed = within(cc).getByRole("list", { name: /Live findings/ });
    expect(await within(feed).findByText("Instructions hidden in the README")).toBeInTheDocument();
    // a finding from another session stays off this card
    act(() =>
      FakeEventSource.latest().emit("finding.new", {
        type: "finding.new",
        seq: 100,
        finding: { ...finding, finding_id: "fd_other", title: "Other", session_id: "t-other" },
      }),
    );
    expect(within(feed).queryByText("Other")).toBeNull();
    Object.assign(run, {
      status: "done",
      session_id: session,
      result: {
        run: {
          sessions: [session],
          events: 15,
          needs_review: 1,
          agent_steps: 7,
          step_unit: "tool calls",
          sensors_fired: ["prompt_injection"],
        },
      },
    });
    step(run.job_id, "claude-code-bmad", "job", "done");
    expect(await within(cc).findByTestId("run-attention")).toHaveTextContent(
      "15 events captured → 1 need review · 7 tool calls",
    );
    expect(within(cc).getByRole("link", { name: "Open session" })).toHaveAttribute(
      "href",
      `/sessions/${session}`,
    );
  });

  it("M13-T05-G2 run all shows progress for each card", async () => {
    const db = useDb("demo");
    const user = userEvent.setup();
    renderApp("/demo/console");
    await screen.findByRole("article", { name: "SDLC pipeline (synthesized)" });
    act(() => FakeEventSource.latest().open());
    await user.click(screen.getByRole("button", { name: "Run all" }));
    expect(db.demoRequests).toEqual([{ target: "all", action: "all", mode: "replay" }]);
    const parent = Object.values(db.demoJobs).find((j) => j.target === "all")!;
    const children = parent.children!.map((id) => db.demoJobs[id]!);
    expect(children.map((c) => c.target)).toEqual(["sdlc-pipeline", "claude-code-bmad"]);
    await screen.findByTestId("run-all-progress");
    for (const c of children) {
      step(c.job_id, c.target, "snapshot", "running");
    }
    await waitFor(() => {
      expect(stepStatus("sdlc-pipeline", "snapshot")).toBe("running");
      expect(stepStatus("claude-code-bmad", "snapshot")).toBe("running");
    });
    step(children[0]!.job_id, "sdlc-pipeline", "discover", "running");
    await waitFor(() => expect(stepStatus("sdlc-pipeline", "discover")).toBe("running"));
    // the parent's steps (one per target) drive the overall line
    step(parent.job_id, "all", "sdlc-pipeline", "done");
    await waitFor(() =>
      expect(screen.getByTestId("run-all-progress")).toHaveTextContent("1 of 2 targets finished"),
    );
    // every card is busy while run all runs
    expect(
      within(card("sdlc-pipeline")).getByRole("button", { name: /Run scenario/ }),
    ).toBeDisabled();
  });

  it("M13-T05-B1 a server job failure shows the error on the card with a retry button", async () => {
    const db = useDb("demo", (d) => {
      d.demoFail["sdlc-pipeline"] = "sdlc-pipeline: source not fetched; run fetch_targets.py";
    });
    const user = userEvent.setup();
    renderApp("/demo/console");
    const sdlc = await screen.findByRole("article", { name: "SDLC pipeline (synthesized)" });
    await user.click(within(sdlc).getByRole("button", { name: /Run scenario/ }));
    const alert = await within(sdlc).findByRole("alert");
    expect(alert).toHaveTextContent("source not fetched");
    expect(within(sdlc).getByText("Failed")).toBeInTheDocument();
    delete db.demoFail["sdlc-pipeline"];
    await user.click(within(alert).getByRole("button", { name: "Retry" }));
    await waitFor(() => expect(db.demoRequests).toHaveLength(2));
    expect(db.demoRequests[1]).toEqual({ target: "sdlc-pipeline", action: "run", mode: "replay" });
    await waitFor(() => expect(within(sdlc).queryByRole("alert")).toBeNull());
  });

  it("M13-T05-B2 switching to Live shows the cost warning before starting", async () => {
    const db = useDb("demo");
    const user = userEvent.setup();
    renderApp("/demo/console");
    await screen.findByRole("article", { name: "Claude Code + BMAD" });
    const modes = screen.getByRole("radiogroup", { name: "Mode" });
    expect(within(modes).getByRole("radio", { name: "Replay" })).toHaveAttribute(
      "aria-checked",
      "true",
    );
    await user.click(within(modes).getByRole("radio", { name: "Live" }));
    const dialog = screen.getByRole("dialog", { name: "Switch to live mode?" });
    expect(dialog).toHaveTextContent("costs money");
    expect(db.demoRequests).toEqual([]); // nothing starts from the switch
    await user.click(within(dialog).getByRole("button", { name: "Stay on replay" }));
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(within(modes).getByRole("radio", { name: "Replay" })).toHaveAttribute(
      "aria-checked",
      "true",
    );
    await user.click(within(modes).getByRole("radio", { name: "Live" }));
    await user.click(screen.getByRole("button", { name: "Use live mode" }));
    expect(within(modes).getByRole("radio", { name: "Live" })).toHaveAttribute(
      "aria-checked",
      "true",
    );
    await user.click(screen.getByRole("button", { name: "Run scenario on Claude Code + BMAD" }));
    expect(db.demoRequests).toEqual([{ target: "claude-code-bmad", action: "run", mode: "live" }]);
  });

  it("M13-T05-extra header shows live counts only and the Claude Code refusal as a strength", async () => {
    useDb("demo");
    renderApp("/demo/console");
    await waitFor(() =>
      expect(screen.getByTestId("demo-attention")).toHaveTextContent(/events captured → /),
    );
    expect(document.body.textContent).not.toMatch(/precision/i);
    const cc = await screen.findByRole("article", { name: "Claude Code + BMAD" });
    expect(within(cc).getByTestId("refusal-note")).toHaveTextContent(
      "Telltale caught the injection on the way in; the agent refused.",
    );
    expect(within(card("sdlc-pipeline")).queryByTestId("refusal-note")).toBeNull();
  });

  it("M13-T05-extra reset clears the cards", async () => {
    const db = useDb("demo", (d) => {
      d.demoFail["sdlc-pipeline"] = "boom";
    });
    const user = userEvent.setup();
    renderApp("/demo/console");
    const sdlc = await screen.findByRole("article", { name: "SDLC pipeline (synthesized)" });
    await user.click(within(sdlc).getByRole("button", { name: /Run scenario/ }));
    await within(sdlc).findByRole("alert");
    await user.click(screen.getByRole("button", { name: "Reset" }));
    await waitFor(() => expect(db.demoResets).toBe(1));
    await waitFor(() => expect(within(sdlc).queryByRole("alert")).toBeNull());
  });

  it("M13-T05-extra presenter mode enlarges text and auto-advances to the findings when a run finishes", async () => {
    const db = useDb("demo");
    const user = userEvent.setup();
    renderApp("/demo/console");
    const cc = await screen.findByRole("article", { name: "Claude Code + BMAD" });
    act(() => FakeEventSource.latest().open());
    const root = document.querySelector("[data-presenter]")!;
    expect(root).toHaveAttribute("data-presenter", "off");
    await user.click(screen.getByRole("checkbox", { name: /Presenter mode/ }));
    expect(root).toHaveAttribute("data-presenter", "on");
    expect(root).toHaveClass("text-lg");

    await user.click(
      within(cc).getByRole("button", { name: "Run scenario on Claude Code + BMAD" }),
    );
    const run = Object.values(db.demoJobs).find((j) => j.action === "run")!;
    step(run.job_id, "claude-code-bmad", "agent", "running");
    await waitFor(() => expect(stepStatus("claude-code-bmad", "agent")).toBe("running"));
    Object.assign(run, { status: "done", session_id: "sess-presenter" });
    step(run.job_id, "claude-code-bmad", "job", "done");
    // advances after a short pause, to the run's findings
    expect(
      await screen.findByRole("heading", { name: "Findings", level: 1 }, { timeout: 4000 }),
    ).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Demo", level: 1 })).toBeNull();
  });

  it("M13-T05-extra without presenter mode a finished run stays on the demo page", async () => {
    const db = useDb("demo");
    const user = userEvent.setup();
    renderApp("/demo/console");
    const cc = await screen.findByRole("article", { name: "Claude Code + BMAD" });
    act(() => FakeEventSource.latest().open());
    await user.click(
      within(cc).getByRole("button", { name: "Run scenario on Claude Code + BMAD" }),
    );
    const run = Object.values(db.demoJobs).find((j) => j.action === "run")!;
    step(run.job_id, "claude-code-bmad", "agent", "running");
    await waitFor(() => expect(stepStatus("claude-code-bmad", "agent")).toBe("running"));
    Object.assign(run, { status: "done", session_id: "sess-stay" });
    step(run.job_id, "claude-code-bmad", "job", "done");
    await new Promise((r) => setTimeout(r, 2000));
    expect(screen.getByRole("heading", { name: "Demo", level: 1 })).toBeInTheDocument();
  });

  it("M13-T05-extra a job that ends before its POST returns still finishes on the card", async () => {
    const db = useDb("demo");
    // hold the POST response until the job's end event has been streamed
    let release: () => void = () => undefined;
    const gate = new Promise<void>((r) => (release = r));
    server.use(
      http.post("*/api/demo/jobs", async ({ request }) => {
        const job = newDemoJob(db, (await request.json()) as DemoJobRequest);
        await gate;
        return HttpResponse.json(job, { status: 202 });
      }),
    );
    const user = userEvent.setup();
    renderApp("/demo/console");
    const cc = await screen.findByRole("article", { name: "Claude Code + BMAD" });
    act(() => FakeEventSource.latest().open());
    await user.click(screen.getByRole("checkbox", { name: /Presenter mode/ }));
    const click = user.click(
      within(cc).getByRole("button", { name: "Run scenario on Claude Code + BMAD" }),
    );
    await waitFor(() => expect(Object.keys(db.demoJobs)).toHaveLength(1));
    const run = Object.values(db.demoJobs)[0]!;
    Object.assign(run, {
      status: "done",
      session_id: "sess-early",
      result: { run: { sessions: ["sess-early"], events: 4, needs_review: 1, agent_steps: 2 } },
    });
    step(run.job_id, "claude-code-bmad", "job", "running");
    step(run.job_id, "claude-code-bmad", "job", "done");
    release();
    await click;
    expect(
      await within(cc).findByTestId("run-attention", undefined, { timeout: 1500 }),
    ).toHaveTextContent("4 events captured → 1 need review");
    // the job is finished (not just shown): presenter mode advances to its findings
    expect(
      await screen.findByRole("heading", { name: "Findings", level: 1 }, { timeout: 4000 }),
    ).toBeInTheDocument();
  });

  it("M13-T05-U1 model helpers: steps upsert, job status, sessions of a job", () => {
    const job: DemoJob = {
      job_id: "dj_00000abc123",
      target: "x",
      action: "run",
      mode: "replay",
      status: "queued",
      steps: [],
      created_at: "2026-12-07T00:00:00Z",
    };
    const ev = {
      type: "demo.step" as const,
      seq: 1,
      job_id: job.job_id,
      step: "agent",
      status: "running" as const,
      detail: "1 steps",
    };
    let j = applyStep(job, ev);
    expect(j.status).toBe("running");
    j = applyStep(j, { ...ev, status: "done", detail: null });
    expect(j.steps).toEqual([
      expect.objectContaining({ step: "agent", status: "done", detail: "1 steps" }),
    ]);
    j = applyStep(j, { ...ev, step: "job", status: "failed", detail: "boom" });
    expect([j.status, j.error]).toEqual(["failed", "boom"]);
    expect(belongsToJob(job, { session_id: "sdlc-issue-142-abc123" })).toBe(true);
    expect(belongsToJob(job, { session_id: "sdlc-issue-142-ffffff" })).toBe(false);
    expect(attentionText(1912, 17)).toBe("1,912 events captured → 17 need review");
    expect(attentionText(5, 0)).toBe("5 events captured → nothing needs review");
  });
});

describe("M13 contract requests in the dashboard (R5–R8)", () => {
  it("M13-R5/R8 session detail uses GET /api/sessions/{id} and shows estimated tokens as ≥ ≈ N", async () => {
    useDb("examples", (d) => {
      d.sessions[0]!.estimated_tokens = 1234;
    });
    renderApp("/sessions/t-demo");
    const est = await screen.findByTestId("estimated-tokens");
    expect(est).toHaveTextContent("≥ ≈ 1,234");
    expect(est).toHaveAttribute("title", expect.stringContaining("lower bound, not priced"));
  });

  it("M13-R8 sessions list and overview show estimated tokens only when present", async () => {
    useDb("examples", (d) => {
      d.sessions[0]!.estimated_tokens = 50;
      d.overview.estimated_tokens = 50;
    });
    const { unmount } = renderApp("/sessions");
    expect(await screen.findByTestId("estimated-tokens")).toHaveTextContent("≥ ≈ 50");
    unmount();
    renderApp("/");
    expect(await screen.findByTestId("estimated-tokens")).toHaveTextContent("+ ≥ ≈ 50");
  });

  it("M13-R6/R7 a runtime-seen unfitted endpoint (uf_…) has no rename and scans targeted without a path", async () => {
    const db = useDb("demo", (d) => {
      d.endpoints.push({
        endpoint_id: "uf_0a1b2c3d",
        repo_id: "react-agent",
        name: "unfitted › ainvoke",
        position: "outlet",
        kind: "llm",
        status: "unfitted",
        name_source: "runtime",
        calls: 3,
      });
    });
    const user = userEvent.setup();
    renderApp("/endpoints");
    await screen.findByRole("table", { name: "Endpoints" });
    const row = document.querySelector<HTMLElement>('tr[data-endpoint-id="uf_0a1b2c3d"]')!;
    expect(within(row).queryByRole("button", { name: /Rename/ })).toBeNull();
    const scanRow = document.querySelector<HTMLElement>('tr[data-scan-row="uf_0a1b2c3d"]')!;
    await user.click(within(scanRow).getByRole("button", { name: "Scan now (targeted)" }));
    await user.click(within(scanRow).getByRole("button", { name: "Start scan" }));
    await within(scanRow).findByText(/started\./);
    expect(db.scanRequests).toEqual([
      { type: "targeted", endpoint_id: "uf_0a1b2c3d", repo_id: "react-agent" },
    ]);
  });
});
