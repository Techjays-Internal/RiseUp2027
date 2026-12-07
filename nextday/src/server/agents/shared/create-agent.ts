import "server-only";
import {
    Agent,
    type MessageData,
    type Plugin,
    type ToolList,
} from "@strands-agents/sdk";
import { type AgentActivity, traceAgent } from "./activity";
import {
    applyToolBudget,
    type BudgetLog,
    type ToolBudget,
} from "./guardrails/tool-budget";
import { createModel } from "./model";
import type { RunTrace } from "./run-trace";
import { skillsPlugin } from "./skills";

export interface AgentSpec {
    name: string;
    description: string;
    systemPrompt: string;
    tools?: ToolList;
    skillsDir?: string;
    messages?: MessageData[];
    traceAttributes?: Record<string, string>;
    activity?: AgentActivity;
    plugins?: Plugin[];
    trace?: RunTrace;
    toolBudget?: ToolBudget;
    budgetLog?: BudgetLog[];
}

export function createAgent({
    name,
    description,
    systemPrompt,
    tools = [],
    skillsDir,
    messages,
    traceAttributes,
    activity,
    plugins = [],
    trace,
    toolBudget,
    budgetLog,
}: AgentSpec) {
    const agent = new Agent({
        name,
        description,
        model: createModel(),
        systemPrompt,
        tools,
        messages,
        plugins: [...(skillsDir ? [skillsPlugin(skillsDir)] : []), ...plugins],
        printer: false,
        retryStrategy: null,
        traceAttributes,
    });
    if (activity) traceAgent(agent, activity);
    if (toolBudget) applyToolBudget(agent, toolBudget, budgetLog);
    trace?.attach(agent);
    return agent;
}
