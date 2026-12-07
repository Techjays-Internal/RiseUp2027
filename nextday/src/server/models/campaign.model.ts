import "server-only";
import mongoose, { type Types } from "mongoose";

const { model, models, Schema } = mongoose;

export const CAMPAIGN_STATUSES = [
    "running",
    "needs_input",
    "awaiting_approval",
    "publishing",
    "published",
    "failed",
    "completed",
    "stopped",
] as const;
export type CampaignStatus = (typeof CAMPAIGN_STATUSES)[number];
export const PUBLISH_MODES = ["approval", "auto"] as const;
export type PublishMode = (typeof PUBLISH_MODES)[number];

const campaignSchema = new Schema(
    {
        userId: { type: Schema.Types.ObjectId, required: true },
        chatSessionId: { type: Schema.Types.ObjectId },
        title: { type: String, required: true },
        brief: { type: String, required: true },
        publishMode: { type: String, enum: PUBLISH_MODES, default: "approval" },
        status: { type: String, enum: CAMPAIGN_STATUSES, default: "running" },
        postIds: { type: [Schema.Types.ObjectId], default: [] },
        questions: { type: [String], default: undefined },
        summary: String,
        permalink: String,
        eventCount: { type: Number, default: 0 },
    },
    { timestamps: true, collection: "campaigns" },
);
campaignSchema.index({ userId: 1, updatedAt: -1 });

export interface CampaignDoc {
    _id: Types.ObjectId;
    userId: Types.ObjectId;
    chatSessionId?: Types.ObjectId;
    title: string;
    brief: string;
    publishMode: PublishMode;
    status: CampaignStatus;
    postIds: Types.ObjectId[];
    questions?: string[];
    summary?: string;
    permalink?: string;
    eventCount: number;
    createdAt: Date;
    updatedAt: Date;
}

export const Campaign = models.Campaign ?? model("Campaign", campaignSchema);
