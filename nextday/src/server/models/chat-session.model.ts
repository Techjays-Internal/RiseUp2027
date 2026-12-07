import "server-only";
import mongoose, { type Types } from "mongoose";
import { type ChatMessageDoc, chatMessageSchema } from "./chat-message.schema";

const { model, models, Schema } = mongoose;

const chatSessionSchema = new Schema(
    {
        userId: { type: Schema.Types.ObjectId, required: true },
        title: { type: String, default: null },
        messages: { type: [chatMessageSchema], default: [] },
        agentMessages: { type: [Schema.Types.Mixed], default: [] },
        datasetIds: { type: [String], default: [] },
    },
    { timestamps: true, collection: "chat_sessions" },
);
chatSessionSchema.index({ userId: 1, updatedAt: -1 });

export interface ChatSessionDoc {
    _id: Types.ObjectId;
    userId: Types.ObjectId;
    title: string | null;
    messages: ChatMessageDoc[];
    agentMessages: unknown[];
    datasetIds?: string[];
    createdAt: Date;
    updatedAt: Date;
}

export interface ChatSessionListItem {
    _id: Types.ObjectId;
    title: string | null;
    createdAt: Date;
    updatedAt: Date;
    messageCount: number;
}

export const ChatSession =
    models.ChatSession ?? model("ChatSession", chatSessionSchema);
