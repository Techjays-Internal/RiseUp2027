import "server-only";
import mongoose, { type Types } from "mongoose";

const { model, models, Schema } = mongoose;

const memorySchema = new Schema(
    {
        userId: { type: Schema.Types.ObjectId, required: true, index: true },
        content: { type: String, required: true },
        category: { type: String, required: true },
        source: { type: String, required: true },
    },
    { timestamps: true, collection: "memories" },
);

export interface MemoryDoc {
    _id: Types.ObjectId;
    userId: Types.ObjectId;
    content: string;
    category: string;
    source: string;
    createdAt: Date;
}

export const Memory = models.Memory ?? model("Memory", memorySchema);
