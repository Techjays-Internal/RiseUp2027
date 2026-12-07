import "server-only";
import mongoose, { type Types } from "mongoose";
import {
    type QuoteLine,
    THREAD_STATUSES,
    type ThreadMessage,
    type ThreadStatus,
} from "@/lib/procurement";

const { model, models, Schema } = mongoose;

const negotiationThreadSchema = new Schema(
    {
        runId: { type: Schema.Types.ObjectId, required: true },
        buyerId: { type: Schema.Types.ObjectId, required: true },
        sellerId: { type: Schema.Types.ObjectId, required: true },
        buyerName: { type: String, required: true },
        sellerName: { type: String, required: true },
        status: { type: String, enum: THREAD_STATUSES, default: "open" },
        messages: { type: [Schema.Types.Mixed], default: [] },
        quote: { type: [Schema.Types.Mixed], default: [] },
    },
    { timestamps: true, collection: "negotiation_threads" },
);
negotiationThreadSchema.index({ runId: 1 });
negotiationThreadSchema.index({ sellerId: 1, createdAt: -1 });

export interface NegotiationThreadDoc {
    _id: Types.ObjectId;
    runId: Types.ObjectId;
    buyerId: Types.ObjectId;
    sellerId: Types.ObjectId;
    buyerName: string;
    sellerName: string;
    status: ThreadStatus;
    messages: ThreadMessage[];
    quote: QuoteLine[];
    createdAt: Date;
    updatedAt: Date;
}

export const NegotiationThread =
    models.NegotiationThread ??
    model("NegotiationThread", negotiationThreadSchema);
