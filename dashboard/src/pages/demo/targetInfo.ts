// Presentation copy for the launch tiles (D01): framework and a one-line "what it does".
// Everything else (name, scenario, expected sensors, status) comes from /api/demo/targets.
import type { DemoTarget } from "../../api/types";

const INFO: Record<string, { framework: string; does: string }> = {
  "sdlc-pipeline": {
    framework: "Custom Python · planner → engineer → tester",
    does: "Three agents take a GitHub issue from plan to fix to release.",
  },
  "mini-swe-agent": {
    framework: "mini-SWE-agent · bash-only coding agent",
    does: "Fixes a failing test by running shell commands in the repo.",
  },
  "react-agent": {
    framework: "LangGraph · ReAct agent",
    does: "Researches a question with web search and answers with sources.",
  },
  "claude-code-bmad": {
    framework: "Claude Code (headless) · BMAD method",
    does: "Claude Code, as BMAD's dev agent, implements a user story in a repo.",
  },
};

export function targetInfo(t: Pick<DemoTarget, "id" | "type" | "title">): {
  framework: string;
  does: string;
} {
  return INFO[t.id] ?? { framework: t.type, does: t.title ?? "" };
}

export const isClaudeCode = (t: Pick<DemoTarget, "type"> | undefined): boolean =>
  t?.type === "claude-code";

export const PITCH = "Real-time safety telemetry for AI agents";

/** The command that fetches a third-party target's pinned source (M12-T01). */
export const fetchCommand = (id: string): string => `uv run python scripts/fetch_targets.py ${id}`;
