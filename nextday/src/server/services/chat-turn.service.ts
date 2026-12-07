import "server-only";
import {
    type OrchestratorTurn,
    runOrchestratorTurn,
} from "@agents/orchestrator/agent";
import { isModelUnavailableError } from "@agents/shared/errors";
import { checkInput } from "@agents/shared/guardrails/input";
import { checkOutput } from "@agents/shared/guardrails/output";
import { HttpError } from "@server/http/errors";
import { NEW_CHAT_TITLE, toChatMessage } from "@server/mappers/chat.mapper";
import type { ChatMessageDoc } from "@server/models/chat-message.schema";
import { chatSessionRepository as chats } from "@server/repositories/chat-session.repository";
import { createKeyedLock } from "@server/utils/keyed-lock";
import type { MessageData } from "@strands-agents/sdk";
import type { ChatTurnResponse } from "@/lib/api-types";
import { notFound, titleFrom } from "./chat.service";
import { ownedDatasetIds } from "./dataset.service";

const turnLock = createKeyedLock();

async function runTurnOrUnavailable(
    input: Parameters<typeof runOrchestratorTurn>[0],
): Promise<OrchestratorTurn> {
    try {
        return await runOrchestratorTurn(input);
    } catch (error) {
        if (!isModelUnavailableError(error)) throw error;
        console.error("[chat] model call failed:", error);
        throw new HttpError(
            503,
            "service_unavailable",
            "The assistant is unavailable right now. Please try again in a moment.",
        );
    }
}

export async function sendChatMessage(
    userId: string,
    sessionId: string,
    content: string,
    requestedDatasetIds?: string[],
): Promise<ChatTurnResponse> {
    const session = await chats.findForUser(sessionId, userId);
    if (!session) throw notFound();
    if (turnLock.isLocked(sessionId)) {
        throw new HttpError(
            409,
            "conflict",
            "Please wait for the assistant to reply before sending another message.",
        );
    }

    return turnLock.run(sessionId, async () => {
        const input = checkInput(content);
        if (!input.ok) {
            console.warn(`[guardrail] input blocked: ${input.rule}`);
            return saveTurn(session, {
                question: { role: "user", content, at: new Date() },
                reply: {
                    role: "assistant",
                    content: input.reply,
                    at: new Date(),
                    guardrails: [input.rule],
                },
                agentMessages: session.agentMessages as MessageData[],
                titleSource: content,
            });
        }
        const safeContent = input.text;
        const datasetIds = await ownedDatasetIds(
            userId,
            requestedDatasetIds ?? session.datasetIds ?? [],
        );
        const question: ChatMessageDoc = {
            role: "user",
            content: safeContent,
            at: new Date(),
            datasetIds: datasetIds.length ? datasetIds : undefined,
        };
        const turn = await runTurnOrUnavailable({
            userId,
            sessionId,
            history: session.agentMessages as MessageData[],
            text: safeContent,
            datasetIds,
        });
        const output = checkOutput(
            turn.reply,
            turn.evidence ? [...turn.evidence, safeContent] : undefined,
        );
        const guardrails = [
            ...input.masked.map((m) => `masked_${m}`),
            ...output.flags,
            ...(turn.budgetLog.length ? ["tool_budget"] : []),
        ];
        if (guardrails.length) {
            console.warn(
                `[guardrail] ${guardrails.join(", ")}`,
                output.ungrounded,
            );
        }
        const reply: ChatMessageDoc = {
            role: "assistant",
            content: output.text,
            at: new Date(),
            toolsUsed: turn.toolsUsed,
            campaignIds: turn.campaignIds.length ? turn.campaignIds : undefined,
            procurementRunIds: turn.procurementRunIds.length
                ? turn.procurementRunIds
                : undefined,
            chartIds: turn.chartIds.length ? turn.chartIds : undefined,
            code: turn.code.length ? turn.code : undefined,
            guardrails: guardrails.length
                ? [...new Set(guardrails)]
                : undefined,
        };
        return saveTurn(session, {
            question,
            reply,
            agentMessages: turn.agentMessages,
            titleSource: safeContent,
            datasetIds,
        });
    });
}

async function saveTurn(
    session: { _id: unknown; title: string | null },
    turn: {
        question: ChatMessageDoc;
        reply: ChatMessageDoc;
        agentMessages: MessageData[];
        titleSource: string;
        datasetIds?: string[];
    },
): Promise<ChatTurnResponse> {
    const updated = await chats.appendTurn(String(session._id), {
        messages: [turn.question, turn.reply],
        agentMessages: turn.agentMessages,
        title: session.title ? undefined : titleFrom(turn.titleSource),
        datasetIds: turn.datasetIds,
    });
    return {
        reply: toChatMessage(turn.reply),
        posts: {},
        title: updated?.title || NEW_CHAT_TITLE,
        updatedAt: (updated?.updatedAt ?? turn.reply.at).toISOString(),
    };
}
