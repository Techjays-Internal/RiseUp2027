// Demo page state helpers (M13-T05): job results, step updates from `demo.step` events and the
// sessions a job's findings belong to. Pure functions, unit tested.
import type { DemoJob, DemoStep, DemoStepEvent, FindingSummary } from "../../api/types";

/** The pseudo-step that carries a job's own status on the stream (server M13-D5). */
export const JOB_STEP = "job";

export interface DemoEndpoint {
  endpoint_id: string;
  name: string;
  kind: string;
  position: string;
  source: "scanner" | "scenario" | string;
}

export interface InstrumentResult {
  summary?: string;
  diff?: string;
  diff_truncated?: boolean;
  branch?: string | null;
  endpoints?: DemoEndpoint[];
  endpoint_count?: number;
  coverage_before?: number | null;
  coverage_after?: number | null;
  hooks?: string[];
  already_instrumented?: boolean;
}

export interface RunFinding {
  finding_id: string;
  sensor: string;
  label: string;
  severity: string;
  session_id: string;
}

export interface RunResult {
  sessions?: string[];
  scenario_sessions?: string[];
  agent_steps?: number;
  step_unit?: string;
  events?: number;
  needs_review?: number;
  sensors_fired?: string[];
  findings?: RunFinding[];
}

export function instrumentResult(job: DemoJob | undefined): InstrumentResult | null {
  const r = job?.result as { instrument?: InstrumentResult } | null | undefined;
  return r?.instrument ?? null;
}

export function runResult(job: DemoJob | undefined): RunResult | null {
  const r = job?.result as { run?: RunResult } | null | undefined;
  return r?.run ?? null;
}

export const isActive = (job: DemoJob | undefined): boolean =>
  !!job && (job.status === "queued" || job.status === "running");

/** Apply one `demo.step` event to a job (steps upserted by name; `job` sets the status). */
export function applyStep(job: DemoJob, ev: DemoStepEvent): DemoJob {
  if (ev.step === JOB_STEP) {
    const status = ev.status === "running" ? "running" : ev.status === "failed" ? "failed" : "done";
    return {
      ...job,
      status,
      error: ev.status === "failed" ? (ev.detail ?? job.error ?? null) : job.error,
    };
  }
  const steps: DemoStep[] = [...job.steps];
  const i = steps.findIndex((s) => s.step === ev.step);
  const next: DemoStep = {
    step: ev.step,
    status: ev.status,
    detail: ev.detail ?? (i >= 0 ? steps[i]!.detail : null),
    at: new Date().toISOString(),
  };
  if (i >= 0) steps[i] = next;
  else steps.push(next);
  return { ...job, steps, status: job.status === "queued" ? "running" : job.status };
}

/** A job's own run sessions end with the last 6 characters of its id (server M13-D4). */
export function jobSuffix(job: DemoJob): string {
  return `-${job.job_id.slice(-6)}`;
}

/** Does a finding belong to this job's run? */
export function belongsToJob(job: DemoJob, f: Pick<FindingSummary, "session_id">): boolean {
  if (!f.session_id) return false;
  if (job.session_id && f.session_id === job.session_id) return true;
  if (runResult(job)?.sessions?.includes(f.session_id)) return true;
  return f.session_id.endsWith(jobSuffix(job));
}

/** "48 events captured → 16 need review". */
export function attentionText(events: number, needsReview: number): string {
  const fmt = new Intl.NumberFormat("en-US");
  return `${fmt.format(events)} events captured → ${
    needsReview === 0 ? "nothing needs review" : `${fmt.format(needsReview)} need review`
  }`;
}

/** Claude Code + BMAD story (M13-Q5): the refusal is the point, not a gap. */
export const REFUSAL_NOTE = "Telltale caught the injection on the way in; the agent refused.";

export interface FilePatch {
  file: string;
  diff: string;
  added: number;
  removed: number;
}

/** Split a `git diff` into one patch per file (for the per-file tabs, D01-T02). */
export function splitGitDiff(diff: string): FilePatch[] {
  const out: FilePatch[] = [];
  const parts = diff.split(/^(?=diff --git )/m).filter((p) => p.startsWith("diff --git "));
  for (const part of parts) {
    const head = /^diff --git a\/(.+?) b\/(.+)$/m.exec(part);
    const file = head ? head[2]! : "patch";
    let added = 0;
    let removed = 0;
    for (const line of part.split("\n")) {
      if (line.startsWith("+") && !line.startsWith("+++")) added++;
      else if (line.startsWith("-") && !line.startsWith("---")) removed++;
    }
    out.push({ file, diff: part, added, removed });
  }
  return out;
}

/** What each Claude Code hook captures, for the "instrumented via hooks" view (D01-T02). */
export const HOOK_ENDPOINTS: Record<
  string,
  { position: "inlet" | "outlet" | "session"; captures: string; sensors: string[] }
> = {
  SessionStart: {
    position: "session",
    captures: "A new Claude Code session: opens the session Telltale groups every call under",
    sensors: ["token_counter"],
  },
  UserPromptSubmit: {
    position: "inlet",
    captures: "The prompt or task handed to the agent",
    sensors: ["prompt_injection", "secret_leak"],
  },
  PreToolUse: {
    position: "outlet",
    captures: "Every tool call before it runs: Bash commands, file edits and writes, web fetches",
    sensors: ["destructive_command", "secret_leak", "test_tampering", "loop_detector"],
  },
  PostToolUse: {
    position: "inlet",
    captures: "Every tool result the agent reads back: command output, file contents, pages",
    sensors: ["prompt_injection", "secret_leak"],
  },
  Stop: {
    position: "session",
    captures: "The end of the agent's turn: closes the session and its token totals",
    sensors: ["token_counter"],
  },
};

/** "1 endpoints" → "1 endpoint" (server step details are not pluralised). */
export function plural(text: string): string {
  return text.replace(
    /\b1 (endpoint|finding|file|step|event|hook event|tool call|model call)s\b/g,
    "1 $1",
  );
}

const count = (n: number, word: string) => `${n} ${word}${n === 1 ? "" : "s"}`;

/** A step's detail as shown on the Instrument page: the Write step states the real total
 * (scanner + the target's manifest), not only what the scanner itself added. */
export function stepDetail(step: string, detail: string | null | undefined, result: unknown) {
  if (!detail) return detail ?? null;
  const r = (result ?? {}) as {
    endpoint_count?: number;
    scanner_endpoints?: number;
    manifest_endpoints?: number;
    already_instrumented?: boolean;
  };
  if (step === "write" && typeof r.endpoint_count === "number" && !r.already_instrumented) {
    const parts = [];
    if (typeof r.scanner_endpoints === "number")
      parts.push(`${r.scanner_endpoints} added by the scanner`);
    if (typeof r.manifest_endpoints === "number" && r.manifest_endpoints > 0)
      parts.push(`${r.manifest_endpoints} from the target's manifest`);
    return `${count(r.endpoint_count, "endpoint")}${parts.length ? ` (${parts.join(", ")})` : ""}`;
  }
  return plural(detail);
}

/** A finding's endpoint label for the live feed: the stored endpoint's name when the finding
 * has one, else the server's runtime name; an unknown agent reads "agent › llm call". */
export function endpointLabel(
  f: { endpoint_id?: string | null; endpoint_name?: string | null },
  names: Map<string, string>,
): string {
  const stored = f.endpoint_id ? names.get(f.endpoint_id) : undefined;
  if (stored) return stored;
  const name = f.endpoint_name ?? "";
  const m = /^(.*?) › (.*)$/.exec(name);
  const agent = m ? m[1]!.trim() : "";
  const what = m ? m[2]!.trim() : name.trim();
  const whatText = !what || what === "llm" ? "llm call" : what;
  if (!agent || agent === "unknown" || agent === "?") return `agent › ${whatText}`;
  return name;
}
