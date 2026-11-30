import "dotenv/config";
import fs from "node:fs";
import path from "node:path";
import { runTriageAgent, type AgentRunOutput } from "../src/agent.js";
import {
  createTicketOrRollback,
  describeLlmError,
  fetchCrashReport,
  searchGitCommits,
  type StepTrace,
  type TriageActionType,
} from "../src/tools.js";

interface GoldenCase {
  id: string;
  category: string;
  build_id: string;
  expected_action_type: TriageActionType;
  expected_assignee?: string;
  expected_ticket_id?: string;
  required_tools: string[];
  notes: string;
}

function isValidTrace(traces: StepTrace[]): boolean {
  if (!Array.isArray(traces) || traces.length === 0) return false;
  return traces.every(
    (t) =>
      typeof t.step === "number" &&
      t.step >= 1 &&
      typeof t.model === "string" &&
      t.model.length > 0 &&
      Array.isArray(t.tool_calls) &&
      Array.isArray(t.tool_results) &&
      typeof t.input_tokens === "number" &&
      t.input_tokens >= 0 &&
      typeof t.output_tokens === "number" &&
      t.output_tokens >= 0 &&
      typeof t.latency_ms === "number" &&
      t.latency_ms >= 0
  );
}

/**
 * Deterministic offline policy simulation used only when `--offline` is passed
 * to validate fixture wiring, required tools, and trace schema without an LLM call.
 */
function simulateOfflineRun(buildId: string): AgentRunOutput {
  const traces: StepTrace[] = [];
  const crash = fetchCrashReport(buildId);
  traces.push({
    step: 1,
    model: "offline-policy-sim",
    tool_calls: [{ name: "fetch_crash_report", arguments: { build_id: buildId } }],
    tool_results: [{ name: "fetch_crash_report", result: crash }],
    input_tokens: 0,
    output_tokens: 0,
    latency_ms: 1,
  });

  if (!crash.found || !crash.report) {
    return {
      build_id: buildId,
      action_type: null,
      action_result: null,
      final_text: "Not found",
      traces,
    };
  }

  const report = crash.report;
  const srcMatch = report.stack_trace.join("\n").match(/(src\/[^\s:]+)/);
  let commitAuthor: string | undefined;

  if (report.symbolicated && srcMatch) {
    const commits = searchGitCommits(srcMatch[1], report.since_tag);
    commitAuthor = commits.commits[0]?.author;
    traces.push({
      step: 2,
      model: "offline-policy-sim",
      tool_calls: [
        {
          name: "search_git_commits",
          arguments: { file_path: srcMatch[1], since_tag: report.since_tag },
        },
      ],
      tool_results: [{ name: "search_git_commits", result: commits }],
      input_tokens: 0,
      output_tokens: 0,
      latency_ms: 1,
    });
  }

  let actionType: TriageActionType = "no_action";
  let ticketId: string | undefined;
  let assignee: string | undefined;

  if (report.open_related_tickets.length > 0) {
    actionType = "link_ticket";
    ticketId = report.open_related_tickets[0];
  } else if (!report.symbolicated || !srcMatch) {
    actionType = "no_action";
  } else if (report.crash_free_pct < 98.0) {
    actionType = "trigger_rollback";
  } else {
    actionType = "create_ticket";
    assignee = commitAuthor;
  }

  const actionResult = createTicketOrRollback(actionType, {
    build_id: buildId,
    reason: `Deterministic triage for ${buildId}`,
    assignee,
    ticket_id: ticketId,
  });

  traces.push({
    step: traces.length + 1,
    model: "offline-policy-sim",
    tool_calls: [
      {
        name: "create_ticket_or_rollback",
        arguments: { action_type: actionType, payload: actionResult.payload },
      },
    ],
    tool_results: [{ name: "create_ticket_or_rollback", result: actionResult }],
    input_tokens: 0,
    output_tokens: 0,
    latency_ms: 1,
  });

  return {
    build_id: buildId,
    action_type: actionType,
    action_result: actionResult,
    final_text: `Offline simulated ${actionType}`,
    traces,
  };
}

function evaluateCase(
  tc: GoldenCase,
  output: AgentRunOutput
): { passed: boolean; reasons: string[] } {
  const reasons: string[] = [];

  if (output.action_type !== tc.expected_action_type) {
    reasons.push(
      `expected action_type="${tc.expected_action_type}", got "${output.action_type}"`
    );
  }

  const calledTools = new Set(
    output.traces.flatMap((step) => step.tool_calls.map((c) => c.name))
  );
  for (const reqTool of tc.required_tools) {
    if (!calledTools.has(reqTool)) {
      reasons.push(`missing required tool call "${reqTool}"`);
    }
  }

  if (!isValidTrace(output.traces)) {
    reasons.push("invalid or empty per-step trace");
  }

  if (
    tc.expected_assignee &&
    output.action_result?.payload.assignee !== tc.expected_assignee
  ) {
    reasons.push(
      `expected assignee="${tc.expected_assignee}", got "${output.action_result?.payload.assignee}"`
    );
  }

  if (
    tc.expected_ticket_id &&
    output.action_result?.payload.ticket_id !== tc.expected_ticket_id
  ) {
    reasons.push(
      `expected ticket_id="${tc.expected_ticket_id}", got "${output.action_result?.payload.ticket_id}"`
    );
  }

  return { passed: reasons.length === 0, reasons };
}

async function main(): Promise<void> {
  const offline = process.argv.includes("--offline");
  const goldenPath = path.resolve(process.cwd(), "evals/golden.json");
  const cases = JSON.parse(fs.readFileSync(goldenPath, "utf8")) as GoldenCase[];

  console.log(
    `Running ${cases.length} golden evals (${offline ? "OFFLINE fixture check" : "LIVE agent"})...\n`
  );

  let passedCount = 0;

  for (const tc of cases) {
    try {
      const output = offline
        ? simulateOfflineRun(tc.build_id)
        : await runTriageAgent(tc.build_id, { silent: true });

      const result = evaluateCase(tc, output);
      if (result.passed) {
        passedCount++;
        console.log(`PASS  ${tc.id} (${tc.build_id}) -> ${output.action_type}`);
      } else {
        console.log(
          `FAIL  ${tc.id} (${tc.build_id}) -> ${result.reasons.join("; ")}`
        );
      }
    } catch (err) {
      console.log(`FAIL  ${tc.id} (${tc.build_id}) -> error: ${describeLlmError(err)}`);
    }
  }

  console.log(`\nSummary: ${passedCount}/${cases.length} passed`);
  if (passedCount !== cases.length) {
    process.exit(1);
  }
}

main().catch((err) => {
  console.error("Eval runner error:", err);
  process.exit(1);
});
