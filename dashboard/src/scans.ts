import type { AgentReport, ScanNode, ScanReport } from "./api/types";
import type { NodeProgress, NodeStatus } from "./stream/scanProgress";
import { SCAN_NODES } from "./api/types";

/** Scanner agent names → contract node names (same mapping as the server's AGENT_NODES). */
const AGENT_NODES: Record<string, ScanNode> = {
  snapshot: "snapshot",
  discover: "discover",
  aggregate: "aggregate",
  name: "name",
  naming: "name",
  plan: "plan",
  patch: "patch",
  verify: "verify",
  write: "write",
};

export const nodeOf = (agent: string): ScanNode => AGENT_NODES[agent] ?? "discover";

/**
 * Status of each scanner node: from the stored report's agent reports (a node that reported
 * is done, or failed if it logged errors) overlaid with live `scan.progress` events.
 */
export function nodeStatuses(
  report: ScanReport | null | undefined,
  live: Partial<Record<ScanNode, NodeProgress>>,
): Record<ScanNode, NodeStatus> {
  const out = Object.fromEntries(SCAN_NODES.map((n) => [n, "pending"])) as Record<
    ScanNode,
    NodeStatus
  >;
  for (const a of report?.agent_reports ?? []) {
    const node = nodeOf(a.agent);
    if (out[node] !== "failed") out[node] = a.errors && a.errors.length > 0 ? "failed" : "done";
  }
  if (report && report.status !== "running") {
    // A finished scan's later nodes that never ran stay pending; verify failing is "failed".
    if (report.status === "needs_human" && out.verify === "done") out.verify = "failed";
  }
  for (const node of SCAN_NODES) {
    const p = live[node];
    if (p) out[node] = p.status;
  }
  return out;
}

interface Verify {
  ast_ok?: boolean;
  ast_violations?: string[];
  tests_passed?: number;
  tests_total?: number;
  session_ok?: boolean;
  smoke_spans?: number;
  endpoints_matched?: number;
  endpoints_expected?: number;
  attempts?: number;
  failures?: string[];
}

export interface HumanReason {
  reason: string;
  check: string;
  attempts: number | null;
}

/** Why a scan needs a human: the verifier's first failure and which check failed. */
export function needsHumanReason(report: ScanReport): HumanReason {
  const v = (report.verify ?? {}) as Verify;
  const agentErrors = (report.agent_reports ?? []).flatMap((a: AgentReport) => a.errors ?? []);
  const reason =
    v.failures?.[0] ??
    agentErrors[0] ??
    "The patch didn't pass verification and nothing was committed.";
  let check = "Verification";
  if (v.ast_ok === false) {
    check = `AST allow-list check${v.ast_violations?.[0] ? `: ${v.ast_violations[0]}` : ""}`;
  } else if (
    v.tests_total !== undefined &&
    v.tests_passed !== undefined &&
    v.tests_passed < v.tests_total
  ) {
    check = `Target tests: ${v.tests_passed}/${v.tests_total} passed`;
  } else if (v.session_ok === false) {
    check = `Smoke run: no session captured (${v.smoke_spans ?? 0} spans)`;
  } else if (
    v.endpoints_expected !== undefined &&
    v.endpoints_matched !== undefined &&
    v.endpoints_matched < v.endpoints_expected
  ) {
    check = `Endpoint match: ${v.endpoints_matched}/${v.endpoints_expected}`;
  }
  return { reason, check, attempts: v.attempts ?? null };
}
