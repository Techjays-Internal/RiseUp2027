import "server-only";
import { connectDb } from "@server/db/connection";
import type { ChatMessageDoc } from "@server/models/chat-message.schema";
import {
    OnboardingSession,
    type OnboardingSessionDoc,
} from "@server/models/onboarding-session.model";
import { isObjectId, toObjectId } from "@server/utils/object-id";
import type { MessageData } from "@strands-agents/sdk";

export const onboardingSessionRepository = {
    async findOpen(userId: string) {
        await connectDb();
        return OnboardingSession.findOne({
            userId: toObjectId(userId),
            complete: false,
        })
            .sort({ createdAt: -1 })
            .lean<OnboardingSessionDoc>();
    },

    async findForUser(sessionId: string, userId: string) {
        if (!isObjectId(sessionId)) return null;
        await connectDb();
        return OnboardingSession.findOne({
            _id: sessionId,
            userId: toObjectId(userId),
        }).lean<OnboardingSessionDoc>();
    },

    async closeOpen(userId: string) {
        await connectDb();
        await OnboardingSession.updateMany(
            { userId: toObjectId(userId), complete: false },
            { $set: { complete: true } },
        );
    },

    async createWithGreeting(userId: string, greeting: string) {
        await connectDb();
        const created = await OnboardingSession.create({
            userId: toObjectId(userId),
            messages: [
                { role: "assistant", content: greeting, at: new Date() },
            ],
            agentMessages: [
                {
                    role: "assistant",
                    content: [{ text: greeting }],
                } satisfies MessageData,
            ],
        });
        return created.toObject() as OnboardingSessionDoc;
    },

    async appendTurn(
        sessionId: string,
        turn: {
            messages: ChatMessageDoc[];
            agentMessages: MessageData[];
            complete: boolean;
        },
    ) {
        await connectDb();
        await OnboardingSession.updateOne(
            { _id: sessionId },
            {
                $push: { messages: { $each: turn.messages } },
                $set: {
                    agentMessages: turn.agentMessages,
                    ...(turn.complete ? { complete: true } : {}),
                },
            },
        );
    },
};
