import "server-only";
import {
    type OnboardingTurnResult,
    runOnboardingTurn,
} from "@agents/onboarding/agent";
import { editGreeting, GREETING } from "@agents/onboarding/prompts";
import { isModelUnavailableError } from "@agents/shared/errors";
import { HttpError } from "@server/http/errors";
import { toChatMessage } from "@server/mappers/chat.mapper";
import { toSessionView } from "@server/mappers/onboarding.mapper";
import type { ChatMessageDoc } from "@server/models/chat-message.schema";
import { onboardingSessionRepository as sessions } from "@server/repositories/onboarding-session.repository";
import { profileRepository } from "@server/repositories/profile.repository";
import { createKeyedLock } from "@server/utils/keyed-lock";
import type { MessageData } from "@strands-agents/sdk";
import type { OnboardingState, OnboardingTurnResponse } from "@/lib/api-types";
import { getProfile } from "./profile.service";

const turnLock = createKeyedLock();

export async function startSession(
    userId: string,
    restart = false,
): Promise<OnboardingState> {
    let session = restart ? null : await sessions.findOpen(userId);
    if (!session) {
        await sessions.closeOpen(userId);
        const profile = await profileRepository.findByUser(userId);
        const greeting = profile?.owner_name
            ? editGreeting(profile.owner_name.split(" ")[0])
            : GREETING;
        session = await sessions.createWithGreeting(userId, greeting);
    }
    return {
        session: toSessionView(session),
        profile: await getProfile(userId),
    };
}

async function runTurnOrUnavailable(
    input: Parameters<typeof runOnboardingTurn>[0],
): Promise<OnboardingTurnResult> {
    try {
        return await runOnboardingTurn(input);
    } catch (error) {
        if (!isModelUnavailableError(error)) throw error;
        console.error("[onboarding] model call failed:", error);
        throw new HttpError(
            503,
            "service_unavailable",
            "The assistant is unavailable right now. Please try again in a moment.",
        );
    }
}

export async function sendMessage(
    userId: string,
    sessionId: string,
    content: string,
): Promise<OnboardingTurnResponse> {
    const session = await sessions.findForUser(sessionId, userId);
    if (!session)
        throw new HttpError(
            404,
            "not_found",
            "This conversation doesn't exist.",
        );
    if (session.complete) {
        throw new HttpError(
            409,
            "conflict",
            "This conversation is finished. Start a new one to edit your profile.",
        );
    }
    if (turnLock.isLocked(sessionId)) {
        throw new HttpError(
            409,
            "conflict",
            "Please wait for the assistant to reply before sending another message.",
        );
    }

    return turnLock.run(sessionId, async () => {
        const userMessage: ChatMessageDoc = {
            role: "user",
            content,
            at: new Date(),
        };
        const result = await runTurnOrUnavailable({
            userId,
            sessionId,
            history: session.agentMessages as MessageData[],
            text: content,
        });
        const reply: ChatMessageDoc = {
            role: "assistant",
            content: result.reply,
            at: new Date(),
            toolsUsed: result.toolsUsed,
        };

        await sessions.appendTurn(sessionId, {
            messages: [userMessage, reply],
            agentMessages: result.agentMessages,
            complete: result.completed,
        });
        if (result.savedFields.length)
            console.info(
                `[onboarding] saved: ${result.savedFields.join(", ")}`,
            );

        return {
            reply: toChatMessage(reply),
            complete: result.completed,
            profile: await getProfile(userId),
        };
    });
}
