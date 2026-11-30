import fs from "node:fs";
import path from "node:path";

export interface CrashReport {
  build_id: string;
  app_version: string;
  since_tag: string;
  platform: string;
  release_channel: string;
  crash_free_pct: number;
  affected_users: number;
  symbolicated: boolean;
  stack_trace: string[];
  breadcrumbs: string[];
  open_related_tickets: string[];
}

export interface GitCommit {
  commit_sha: string;
  tag_since: string;
  file_path: string;
  author: string;
  timestamp: string;
  message: string;
  diff: string;
}

export interface TicketRecord {
  ticket_id: string;
  title: string;
  status: string;
  assignee: string;
  file_path: string;
  created_at: string;
}

export type TriageActionType =
  | "trigger_rollback"
  | "create_ticket"
  | "link_ticket"
  | "no_action";

export interface TriageActionPayload {
  build_id: string;
  reason: string;
  assignee?: string;
  ticket_id?: string;
  title?: string;
  release_channel?: string;
}

export interface StepTrace {
  step: number;
  model: string;
  tool_calls: Array<{ name: string; arguments: Record<string, unknown> }>;
  tool_results: Array<{ name: string; result: unknown }>;
  input_tokens: number;
  output_tokens: number;
  latency_ms: number;
}

const DATA_DIR = path.resolve(process.cwd(), "data");

function readJsonFixture<T>(filename: string): T {
  const fullPath = path.join(DATA_DIR, filename);
  return JSON.parse(fs.readFileSync(fullPath, "utf8")) as T;
}

/**
 * Fetches a crash report by build_id from data/crashes.json and enriches
 * any open_related_tickets with ticket metadata from data/tickets.json.
 */
export function fetchCrashReport(buildId: string): {
  found: boolean;
  report?: CrashReport & { ticket_details: TicketRecord[] };
  error?: string;
} {
  const crashes = readJsonFixture<CrashReport[]>("crashes.json");
  const tickets = readJsonFixture<TicketRecord[]>("tickets.json");
  const match = crashes.find((c) => c.build_id === buildId);

  if (!match) {
    return { found: false, error: `No crash report found for build_id "${buildId}"` };
  }

  const ticketDetails = tickets.filter((t) =>
    match.open_related_tickets.includes(t.ticket_id)
  );

  return {
    found: true,
    report: {
      ...match,
      ticket_details: ticketDetails,
    },
  };
}

/**
 * Searches recent git commits touching file_path since since_tag in data/commits.json.
 */
export function searchGitCommits(
  filePath: string,
  sinceTag: string
): {
  file_path: string;
  since_tag: string;
  commits: GitCommit[];
} {
  const commits = readJsonFixture<GitCommit[]>("commits.json");
  const normalized = filePath.trim();
  const matches = commits.filter(
    (c) =>
      (c.file_path === normalized || c.file_path.endsWith(normalized)) &&
      (!sinceTag || c.tag_since === sinceTag)
  );

  return {
    file_path: normalized,
    since_tag: sinceTag,
    commits: matches,
  };
}

/**
 * Executes the final triage action deterministically (mocked local action).
 */
export function createTicketOrRollback(
  actionType: TriageActionType,
  payload: TriageActionPayload
): {
  ok: boolean;
  action_type: TriageActionType;
  execution_id: string;
  payload: TriageActionPayload;
  timestamp: string;
} {
  const suffix = payload.build_id.replace(/[^a-zA-Z0-9]/g, "");
  return {
    ok: true,
    action_type: actionType,
    execution_id: `${actionType}-${suffix}`,
    payload,
    timestamp: new Date().toISOString(),
  };
}

/**
 * Parses `--build <id>`, `--build=<id>`, or a bare `<id>` from process.argv,
 * falling back to a default build ID.
 */
export function parseBuildIdArg(defaultBuildId = "build-4012"): string {
  const args = process.argv.slice(2);
  const idx = args.indexOf("--build");
  if (idx !== -1 && args[idx + 1]) {
    return args[idx + 1];
  }
  const eqArg = args.find((a) => a.startsWith("--build="));
  if (eqArg) {
    return eqArg.slice("--build=".length);
  }
  // Also accept a bare positional id (`npm run agent -- build-4022`) so it is
  // never silently ignored in favour of the default.
  const positional = args.find((a) => !a.startsWith("--"));
  if (positional) {
    return positional;
  }
  return defaultBuildId;
}

/**
 * Prints a structured per-step trace to stdout.
 */
export function printTraceSummary(traces: StepTrace[]): void {
  console.log("\n=== AGENT EXECUTION TRACE ===");
  let totalIn = 0;
  let totalOut = 0;
  let totalMs = 0;

  for (const t of traces) {
    totalIn += t.input_tokens;
    totalOut += t.output_tokens;
    totalMs += t.latency_ms;
    console.log(JSON.stringify(t, null, 2));
  }

  console.log(
    `\nTotals: steps=${traces.length}, input_tokens=${totalIn}, output_tokens=${totalOut}, latency_ms=${totalMs}`
  );
}

/**
 * Turns an LLM-endpoint failure into one actionable line instead of a nested
 * SDK error dump. Connection failures name the endpoint and the likely fix.
 */
export function describeLlmError(err: unknown): string {
  const baseURL = process.env.OPENAI_BASE_URL || "http://127.0.0.1:8787/v1";
  const seen = new Set<unknown>();
  const parts: string[] = [];
  let cur: unknown = err;
  while (cur && typeof cur === "object" && !seen.has(cur)) {
    seen.add(cur);
    const e = cur as { message?: unknown; code?: unknown; cause?: unknown; lastError?: unknown };
    if (typeof e.message === "string") parts.push(e.message);
    if (typeof e.code === "string") parts.push(e.code);
    cur = e.lastError ?? e.cause;
  }
  const text = parts.join(" | ") || String(err);

  if (/ECONNREFUSED|ENOTFOUND|EHOSTUNREACH|Cannot connect to API|Connection error/i.test(text)) {
    return `Cannot reach the LLM endpoint at ${baseURL}. Is it running? For local SubAPI, start it with \`npm start\` in the SubAPI folder, then retry (see README "Setup").`;
  }
  if (/timed out|timeout|ETIMEDOUT/i.test(text)) {
    return `The LLM endpoint at ${baseURL} timed out. Retry the command; if it keeps happening, check the gateway's load and logs.`;
  }
  const first = parts[0] ?? String(err);
  return `LLM call failed: ${first}`;
}
