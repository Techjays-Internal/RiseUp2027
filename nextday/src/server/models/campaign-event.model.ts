import "server-only";
import mongoose, { type Types } from "mongoose";

const { model, models, Schema } = mongoose;

export const EVENT_KINDS = [
    "agent_started",
    "agent_finished",
    "tool_called",
    "tool_result",
    "message",
    "status",
] as const;
export type CampaignEventKind = (typeof EVENT_KINDS)[number];

const campaignEventSchema = new Schema(
    {
        campaignId: { type: Schema.Types.ObjectId, required: true },
        userId: { type: Schema.Types.ObjectId, required: true },
        seq: { type: Number, required: true },
        at: { type: Date, required: true },
        kind: { type: String, enum: EVENT_KINDS, required: true },
        agent: { type: String, required: true },
        parent: String,
        depth: { type: Number, default: 0 },
        tool: String,
        summary: { type: String, required: true },
        detail: String,
        ok: Boolean,
        durationMs: Number,
    },
    { collection: "campaign_events" },
);
campaignEventSchema.index({ campaignId: 1, seq: 1 });

export interface CampaignEventDoc {
    _id: Types.ObjectId;
    campaignId: Types.ObjectId;
    userId: Types.ObjectId;
    seq: number;
    at: Date;
    kind: CampaignEventKind;
    agent: string;
    parent?: string;
    depth: number;
    tool?: string;
    summary: string;
    detail?: string;
    ok?: boolean;
    durationMs?: number;
}

export const CampaignEvent =
    models.CampaignEvent ?? model("CampaignEvent", campaignEventSchema);
