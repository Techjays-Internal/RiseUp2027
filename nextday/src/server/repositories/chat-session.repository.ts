import "server-only";
import { connectDb } from "@server/db/connection";
import type { ChatMessageDoc } from "@server/models/chat-message.schema";
import {
    ChatSession,
    type ChatSessionDoc,
    type ChatSessionListItem,
} from "@server/models/chat-session.model";
import { isObjectId, toObjectId } from "@server/utils/object-id";
import type { MessageData } from "@strands-agents/sdk";

export const chatSessionRepository = {
    async listByUser(userId: string, limit = 100) {
        await connectDb();
        return ChatSession.aggregate<ChatSessionListItem>([
            { $match: { userId: toObjectId(userId) } },
            { $sort: { updatedAt: -1 } },
            { $limit: limit },
            {
                $project: {
                    title: 1,
                    createdAt: 1,
                    updatedAt: 1,
                    messageCount: { $size: "$messages" },
                },
            },
        ]);
    },

    async create(userId: string) {
        await connectDb();
        const created = await ChatSession.create({
            userId: toObjectId(userId),
        });
        return created.toObject() as ChatSessionDoc;
    },

    async findForUser(sessionId: string, userId: string) {
        if (!isObjectId(sessionId)) return null;
        await connectDb();
        return ChatSession.findOne({
            _id: sessionId,
            userId: toObjectId(userId),
        }).lean<ChatSessionDoc>();
    },

    async appendTurn(
        sessionId: string,
        turn: {
            messages: ChatMessageDoc[];
            agentMessages: MessageData[];
            title?: string;
            datasetIds?: string[];
        },
    ) {
        await connectDb();
        const updated = await ChatSession.findOneAndUpdate(
            { _id: sessionId },
            {
                $push: { messages: { $each: turn.messages } },
                $set: {
                    agentMessages: turn.agentMessages,
                    ...(turn.title ? { title: turn.title } : {}),
                    ...(turn.datasetIds ? { datasetIds: turn.datasetIds } : {}),
                },
            },
            { returnDocument: "after", projection: { title: 1, updatedAt: 1 } },
        ).lean<Pick<ChatSessionDoc, "title" | "updatedAt">>();
        return updated;
    },

    async setFeedback(
        sessionId: string,
        userId: string,
        at: Date,
        feedback: { rating: "up" | "down"; note?: string } | null,
    ) {
        if (!isObjectId(sessionId)) return false;
        await connectDb();
        const { modifiedCount, matchedCount } = await ChatSession.updateOne(
            { _id: sessionId, userId: toObjectId(userId) },
            feedback
                ? {
                      $set: {
                          "messages.$[m].feedback": {
                              ...feedback,
                              at: new Date(),
                          },
                      },
                  }
                : { $unset: { "messages.$[m].feedback": "" } },
            { arrayFilters: [{ "m.at": at, "m.role": "assistant" }] },
        );
        return matchedCount > 0 && modifiedCount > 0;
    },

    async recentFeedback(userId: string, limit = 8) {
        await connectDb();
        return ChatSession.aggregate<{
            rating: "up" | "down";
            note?: string;
            reply: string;
            at: Date;
        }>([
            { $match: { userId: toObjectId(userId) } },
            { $unwind: "$messages" },
            { $match: { "messages.feedback": { $exists: true } } },
            { $sort: { "messages.feedback.at": -1 } },
            { $limit: limit },
            {
                $project: {
                    _id: 0,
                    rating: "$messages.feedback.rating",
                    note: "$messages.feedback.note",
                    reply: { $substrCP: ["$messages.content", 0, 160] },
                    at: "$messages.feedback.at",
                },
            },
        ]);
    },

    async deleteForUser(sessionId: string, userId: string) {
        if (!isObjectId(sessionId)) return false;
        await connectDb();
        const { deletedCount } = await ChatSession.deleteOne({
            _id: sessionId,
            userId: toObjectId(userId),
        });
        return deletedCount > 0;
    },
};
