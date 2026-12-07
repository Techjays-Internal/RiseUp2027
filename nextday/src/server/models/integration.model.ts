import "server-only";
import mongoose, { type Types } from "mongoose";

const { model, models, Schema } = mongoose;

export const INTEGRATION_STATUSES = [
    "pending",
    "connected",
    "disconnected",
    "failed",
] as const;
export type IntegrationStatus = (typeof INTEGRATION_STATUSES)[number];
export type IntegrationProvider = "instagram";

const integrationSchema = new Schema(
    {
        userId: { type: Schema.Types.ObjectId, required: true },
        provider: { type: String, enum: ["instagram"], required: true },
        status: { type: String, enum: INTEGRATION_STATUSES, required: true },
        composioSessionId: String,
        connectedAccountId: String,
        accountId: String,
        accountName: String,
        connectedAt: Date,
        lastError: String,
    },
    { timestamps: true, collection: "integrations" },
);
integrationSchema.index({ userId: 1, provider: 1 }, { unique: true });

export interface IntegrationDoc {
    _id: Types.ObjectId;
    userId: Types.ObjectId;
    provider: IntegrationProvider;
    status: IntegrationStatus;
    composioSessionId?: string;
    connectedAccountId?: string;
    accountId?: string;
    accountName?: string;
    connectedAt?: Date;
    lastError?: string;
    updatedAt: Date;
}

export const Integration =
    models.Integration ?? model("Integration", integrationSchema);
