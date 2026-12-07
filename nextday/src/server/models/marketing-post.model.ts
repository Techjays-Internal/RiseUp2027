import "server-only";
import mongoose, { type Types } from "mongoose";

const { model, models, Schema } = mongoose;

export const POST_STATUSES = [
    "draft",
    "approved",
    "publishing",
    "published",
    "failed",
] as const;
export type PostStatus = (typeof POST_STATUSES)[number];

const marketingPostSchema = new Schema(
    {
        userId: { type: Schema.Types.ObjectId, required: true },
        chatSessionId: { type: Schema.Types.ObjectId },
        campaignId: { type: Schema.Types.ObjectId },
        approvedBy: { type: String, enum: ["owner", "auto"] },
        channel: { type: String, enum: ["instagram"], default: "instagram" },
        brief: { type: String, required: true },
        caption: { type: String, required: true },
        hashtags: { type: [String], default: [] },
        altText: String,
        svg: String,
        review: {
            approved: Boolean,
            summary: String,
            issues: { type: [String], default: undefined },
        },
        status: { type: String, enum: POST_STATUSES, default: "draft" },
        approvedAt: Date,
        publishedAt: Date,
        igMediaId: String,
        permalink: String,
        error: String,
    },
    { timestamps: true, collection: "marketing_posts" },
);
marketingPostSchema.index({ userId: 1, createdAt: -1 });

export interface MarketingPostDoc {
    _id: Types.ObjectId;
    userId: Types.ObjectId;
    chatSessionId?: Types.ObjectId;
    campaignId?: Types.ObjectId;
    approvedBy?: "owner" | "auto";
    channel: "instagram";
    brief: string;
    caption: string;
    hashtags: string[];
    altText?: string;
    svg?: string;
    review?: { approved?: boolean; summary?: string; issues?: string[] };
    status: PostStatus;
    approvedAt?: Date;
    publishedAt?: Date;
    igMediaId?: string;
    permalink?: string;
    error?: string;
    createdAt: Date;
    updatedAt: Date;
}

export const MarketingPost =
    models.MarketingPost ?? model("MarketingPost", marketingPostSchema);
