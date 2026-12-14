import "server-only";
import mongoose, { type Types } from "mongoose";
import {
    type Decision,
    type PurchaseLine,
    RUN_STATUSES,
    type RunStatus,
} from "@/lib/procurement";
import { purchaseLineSchema } from "./purchase-list.model";

const { model, models, Schema } = mongoose;

const procurementRunSchema = new Schema(
    {
        buyerId: { type: Schema.Types.ObjectId, required: true },
        listId: { type: Schema.Types.ObjectId, required: true },
        listFilename: { type: String, required: true },
        lines: { type: [purchaseLineSchema], default: [] },
        chatSessionId: Schema.Types.ObjectId,
        status: { type: String, enum: RUN_STATUSES, default: "running" },
        sellerIds: { type: [Schema.Types.ObjectId], default: [] },
        decision: { type: Schema.Types.Mixed, default: null },
        orderIds: { type: [Schema.Types.ObjectId], default: [] },
        eventSeq: { type: Number, default: 0 },
        error: String,
        finishedAt: Date,
    },
    { timestamps: true, collection: "procurement_runs" },
);
procurementRunSchema.index({ buyerId: 1, createdAt: -1 });

export interface ProcurementRunDoc {
    _id: Types.ObjectId;
    buyerId: Types.ObjectId;
    listId: Types.ObjectId;
    listFilename: string;
    lines: PurchaseLine[];
    chatSessionId?: Types.ObjectId;
    status: RunStatus;
    sellerIds: Types.ObjectId[];
    decision: Decision | null;
    orderIds: Types.ObjectId[];
    eventSeq: number;
    error?: string;
    createdAt: Date;
    finishedAt?: Date;
}

export const ProcurementRun =
    models.ProcurementRun ?? model("ProcurementRun", procurementRunSchema);
