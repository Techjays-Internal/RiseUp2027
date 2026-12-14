import "server-only";
import { businessContext } from "@agents/shared/business-context";
import { RUN_LIMITS } from "@agents/shared/guardrails/run-limits";
import { buildMemoryTools } from "@agents/shared/memory-tools";
import { runAgentTurn } from "@agents/shared/run-turn";
import { type AgentStores, defaultStores } from "@agents/shared/stores";
import type { MessageData } from "@strands-agents/sdk";
import { SYSTEM_PROMPT } from "./prompts";
import { buildOnboardingTools, OnboardingTurnState } from "./tools";

export interface OnboardingTurnInput {
    userId: string;
    sessionId: string;
    history: MessageData[];
    text: string;
    stores?: AgentStores;
    ownTrace?: boolean;
}

export interface OnboardingTurnResult {
    reply: string;
    completed: boolean;
    savedFields: string[];
    toolsUsed: string[];
    agentMessages: MessageData[];
}

export async function runOnboardingTurn({
    stores = defaultStores,
    ...input
}: OnboardingTurnInput): Promise<OnboardingTurnResult> {
    const state = new OnboardingTurnState();
    const turn = await runAgentTurn({
        ...input,
        name: "onboarding",
        description:
            "Learns about a new owner and their business and saves the business profile.",
        systemPrompt:
            SYSTEM_PROMPT + (await businessContext(stores, input.userId)),
        tools: [
            ...buildOnboardingTools(stores.profiles, input.userId, state),
            ...buildMemoryTools(stores.memories, input.userId, "onboarding"),
        ],
        fallbackReply: "Sorry, I didn't catch that. Could you say it again?",
        limits: RUN_LIMITS.onboarding,
    });
    return {
        ...turn,
        completed: state.completed,
        savedFields: [...state.savedFields].sort(),
    };
}
