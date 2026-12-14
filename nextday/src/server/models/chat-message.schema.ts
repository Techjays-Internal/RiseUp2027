import "server-only";
import mongoose from "mongoose";

const { Schema } = mongoose;

export const chatMessageSchema = new Schema(
    {
        role: { type: String, enum: ["user", "assistant"], required: true },
        content: { type: String, required: true },
        at: { type: Date, required: true },
        toolsUsed: { type: [String], default: undefined },
        postIds: { type: [String], default: undefined },
        campaignIds: { type: [String], default: undefined },
        procurementRunIds: { type: [String], default: undefined },
        datasetIds: { type: [String], default: undefined },
        chartIds: { type: [String], default: undefined },
        code: { type: [String], default: undefined },
        guardrails: { type: [String], default: undefined },
        feedback: {
            type: new Schema(
                {
                    rating: {
                        type: String,
                        enum: ["up", "down"],
                        required: true,
                    },
                    note: String,
                    at: { type: Date, required: true },
                },
                { _id: false },
            ),
            default: undefined,
        },
    },
    { _id: false },
);

export interface ChatMessageDoc {
    role: "user" | "assistant";
    content: string;
    at: Date;
    toolsUsed?: string[];
    postIds?: string[];
    campaignIds?: string[];
    procurementRunIds?: string[];
    datasetIds?: string[];
    chartIds?: string[];
    code?: string[];
    guardrails?: string[];
    feedback?: { rating: "up" | "down"; note?: string; at: Date };
}
