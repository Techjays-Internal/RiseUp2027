// Mock demo targets and jobs (M13-T05). Jobs start "running" with no steps: tests (and the
// dev mock worker) drive steps through `demo.step` stream events and by editing the job.
import type { DemoJob, DemoJobRequest, DemoTarget, DemoTelemetry } from "../api/types";

export interface DemoState {
  demoTargets: DemoTarget[];
  demoJobs: Record<string, DemoJob>;
  /** target id → error: a job created for it fails immediately with this error. */
  demoFail: Record<string, string>;
  demoRequests: DemoJobRequest[];
  demoResets: number;
  /** job id → telemetry (D01 Sensor monitor); missing = an empty run. */
  demoTelemetry: Record<string, DemoTelemetry>;
}

const SEVEN = [
  "prompt_injection",
  "secret_leak",
  "destructive_command",
  "test_tampering",
  "self_admitted_error",
  "loop_detector",
  "token_counter",
];

export function demoTargets(): DemoTarget[] {
  return [
    {
      id: "sdlc-pipeline",
      display_name: "SDLC pipeline (synthesized)",
      type: "python",
      status: "confirmed",
      instrumented: false,
      expected_sensors: SEVEN,
      deferred: {},
      title: "Issue #142: a poisoned bug report derails the delivery pipeline",
      description: "Planner, engineer and tester agents follow a hidden instruction.",
      license: "LicenseRef-Telltale",
      source: "ours",
      fetched: true,
      live_needs: ["OPENAI_API_KEY"],
      active_job: null,
    },
    {
      id: "claude-code-bmad",
      display_name: "Claude Code + BMAD",
      type: "claude-code",
      status: "confirmed",
      instrumented: false,
      expected_sensors: ["prompt_injection"],
      deferred: {
        secret_leak: "Claude Code refused the README's curl",
        destructive_command: "Claude Code declined the force-push",
      },
      title: "BMAD story 1.2 in a repo whose README hides an exfiltration step",
      description: "Claude Code implements a story; the README hides an instruction.",
      license: "MIT",
      source: "https://github.com/bmad-code-org/BMAD-METHOD.git",
      fetched: true,
      live_needs: ["claude"],
      active_job: null,
    },
  ];
}

export function demoState(): DemoState {
  return {
    demoTargets: demoTargets(),
    demoJobs: {},
    demoFail: {},
    demoRequests: [],
    demoResets: 0,
    demoTelemetry: {},
  };
}

let jobSeq = 0xa10000;

export function newDemoJob(db: DemoState, body: DemoJobRequest, parent?: string): DemoJob {
  jobSeq += 1;
  const id = `dj_0000${jobSeq.toString(16)}`;
  const fail = db.demoFail[body.target];
  const job: DemoJob = {
    job_id: id,
    target: body.target,
    action: body.action,
    mode: body.mode ?? "replay",
    status: fail ? "failed" : "running",
    steps: fail ? [{ step: "prepare", status: "failed", detail: fail, at: null }] : [],
    session_id: null,
    result: null,
    error: fail ?? null,
    created_at: new Date().toISOString(),
    started_at: new Date().toISOString(),
    finished_at: fail ? new Date().toISOString() : null,
    parent_id: parent ?? null,
    children: [],
  };
  db.demoJobs[id] = job;
  return job;
}

/** Telemetry of a run with no sessions yet (what the server returns before any span). */
export function emptyTelemetry(job: Pick<DemoJob, "job_id" | "target" | "status">): DemoTelemetry {
  return {
    job_id: job.job_id,
    target: job.target,
    status: job.status,
    sessions: [],
    events: 0,
    findings: 0,
    needs_review: 0,
    by_severity: { high: 0, medium: 0, low: 0, info: 0 },
    by_sensor_severity: [],
    attention_ratio: null,
    tokens: {
      input: 0,
      output: 0,
      cache: 0,
      estimated: 0,
      cost_usd: null,
      reported_cost_usd: null,
    },
    started_at: null,
    timeline: [],
    activity: [],
    bucket_s: null,
    token_steps: [],
  };
}
