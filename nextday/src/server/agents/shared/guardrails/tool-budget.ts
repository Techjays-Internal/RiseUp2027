import "server-only";
import { type Agent, BeforeToolCallEvent } from "@strands-agents/sdk";

export interface ToolBudget {
    total?: number;
    perTool?: Record<string, number>;
}

export interface BudgetLog {
    tool: string;
    reason: string;
}

export function applyToolBudget(
    agent: Agent,
    budget: ToolBudget,
    log?: BudgetLog[],
) {
    const counts = new Map<string, number>();
    let total = 0;
    agent.addHook(BeforeToolCallEvent, (event) => {
        const name = event.toolUse.name;
        if (name === "skills") return;
        const used = counts.get(name) ?? 0;
        const limit = budget.perTool?.[name];
        let reason: string | null = null;
        if (limit !== undefined && used >= limit) {
            reason = `The limit of ${limit} call(s) to ${name} for this request is reached. Answer with what you already have.`;
        } else if (budget.total !== undefined && total >= budget.total) {
            reason = `The limit of ${budget.total} tool calls for this request is reached. Answer with what you already have.`;
        }
        if (reason) {
            event.cancel = reason;
            log?.push({ tool: name, reason });
            return;
        }
        counts.set(name, used + 1);
        total += 1;
    });
}
