import "server-only";
import { createAgent } from "@agents/shared/create-agent";
import type { RunTrace } from "@agents/shared/run-trace";
import type { AnalystContext } from "./context";
import { filesContext, SYSTEM_PROMPT } from "./prompts";
import { analystTools } from "./tools";

export const DATA_ANALYST = "data_analyst";

export const ANALYST_TOOL_BUDGET = {
    total: 16,
    perTool: { run_python: 4, forecast: 6 },
};

export function buildDataAnalyst(
    ctx: AnalystContext,
    businessContext: string,
    trace?: RunTrace,
) {
    return createAgent({
        name: DATA_ANALYST,
        description:
            "Answers questions, forecasts demand and draws charts from the owner's attached sales files.",
        systemPrompt:
            SYSTEM_PROMPT +
            filesContext([...ctx.files.values()], ctx.ports.today()) +
            businessContext,
        tools: analystTools(ctx),
        skillsDir: "orchestrator/subagents/data-analyst/skills",
        trace,
        toolBudget: ANALYST_TOOL_BUDGET,
        budgetLog: ctx.budgetLog,
    });
}
