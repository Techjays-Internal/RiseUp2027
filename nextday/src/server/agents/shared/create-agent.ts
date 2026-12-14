import "server-only";
import {
    Agent,
    type MessageData,
    type Model,
    type Plugin,
    type ToolList,
} from "@strands-agents/sdk";
import { type AgentActivity, traceAgent } from "./activity";
import {
    applyContextCompaction,
    type CompactionOptions,
    DEFAULT_COMPACTION,
} from "./context-window";
import { currentRunBudget, type RunBudget } from "./guardrails/run-limits";
import {
    applyToolBudget,
    type BudgetLog,
    type ToolBudget,
} from "./guardrails/tool-budget";
import { applyToolOutputGuard } from "./guardrails/tool-output";
import { createModel, MODEL_RETRY, NetworkRetryStrategy } from "./model";
import type { RunTrace } from "./run-trace";
import { skillsPlugin } from "./skills";

export interface AgentSpec {
    name: string;
    label?: string;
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
    runBudget?: RunBudget;
    compaction?: CompactionOptions;
    model?: Model;
    retry?: typeof MODEL_RETRY;
}

export function createAgent({
    name,
    label = name,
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
    runBudget = currentRunBudget(),
    compaction = DEFAULT_COMPACTION,
    model,
    retry = MODEL_RETRY,
}: AgentSpec) {
    const agent = new Agent({
        name,
        description,
        model: model ?? createModel(),
        systemPrompt,
        tools,
        messages,
        plugins: [...(skillsDir ? [skillsPlugin(skillsDir)] : []), ...plugins],
        printer: false,
        retryStrategy: new NetworkRetryStrategy(retry, (error) =>
            runBudget?.note("model_retry", label, error.message.slice(0, 120)),
        ),
        traceAttributes,
    });
    trace?.attach(agent, label);
    if (activity) traceAgent(agent, activity);
    if (toolBudget) applyToolBudget(agent, toolBudget, budgetLog);
    runBudget?.attach(agent, label);
    applyToolOutputGuard(agent, (tool, found) =>
        runBudget?.note(
            "tool_output_injection",
            label,
            `${tool}: ${found.length} pattern(s)`,
        ),
    );
    applyContextCompaction(agent, compaction, ({ trimmed, tokens }) =>
        runBudget?.note(
            "context_trimmed",
            label,
            `${trimmed} older tool result(s) trimmed at ~${tokens} tokens`,
        ),
    );
    return agent;
}
