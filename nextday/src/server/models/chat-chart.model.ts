import "server-only";
import mongoose, { type Types } from "mongoose";

const { model, models, Schema } = mongoose;

const chatChartSchema = new Schema(
    {
        userId: { type: Schema.Types.ObjectId, required: true },
        sessionId: { type: String, required: true },
        png: { type: Buffer, required: true },
    },
    { timestamps: true, collection: "chat_charts" },
);
chatChartSchema.index({ userId: 1, sessionId: 1 });

export interface ChatChartDoc {
    _id: Types.ObjectId;
    userId: Types.ObjectId;
    sessionId: string;
    png: Buffer;
    createdAt: Date;
}

export const ChatChart =
    models.ChatChart ?? model("ChatChart", chatChartSchema);
