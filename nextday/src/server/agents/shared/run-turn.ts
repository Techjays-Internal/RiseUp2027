import "server-only";
import { asRootTrace } from "@server/telemetry/tracing";
import { runInBackground } from "@server/utils/background";
import type { MemoryManager, MessageData, ToolList } from "@strands-agents/sdk";
import { createAgent } from "./create-agent";
import {
    RUN_LIMITS,
    RunBudget,
    type RunLimits,
    withRunBudget,
} from "./guardrails/run-limits";
import type { BudgetLog, ToolBudget } from "./guardrails/tool-budget";
import { replyText, toolsUsedSince } from "./result";

export interface AgentTurnInput {
    name: string;
    description: string;
    systemPrompt: string;
    tools: ToolList;
    skillsDir?: string;
    userId: string;
    sessionId: string;
    history: MessageData[];
    text: string;
    fallbackReply: string;
    ownTrace?: boolean;
    memory?: MemoryManager;
    toolBudget?: ToolBudget;
    budgetLog?: BudgetLog[];
    limits?: RunLimits;
}

export interface AgentTurn {
    reply: string;
    toolsUsed: string[];
    agentMessages: MessageData[];
    usage: ReturnType<RunBudget["summary"]>;
}

export async function runAgentTurn({
    userId,
    sessionId,
    history,
    text,
    fallbackReply,
    ownTrace = true,
    memory,
    limits = RUN_LIMITS.chat,
    ...spec
}: AgentTurnInput): Promise<AgentTurn> {
    const budget = new RunBudget(limits);
    const agent = createAgent({
        runBudget: budget,
        ...spec,
        messages: history,
        plugins: memory ? [memory] : [],
        traceAttributes: { "session.id": sessionId, "user.id": userId },
    });

    const before = agent.messages.length;
    const invoke = () => withRunBudget(budget, () => agent.invoke(text));
    const result = await (ownTrace ? asRootTrace(invoke) : invoke());
    if (memory) runInBackground("memory", () => memory.flush());

    return {
        reply: replyText(result) || fallbackReply,
        toolsUsed: toolsUsedSince(agent, before),
        agentMessages: agent.messages.map((m) => m.toJSON()),
        usage: budget.summary(),
    };
}
