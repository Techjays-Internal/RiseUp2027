import "server-only";
import mongoose, { type Types } from "mongoose";
import {
    PROCUREMENT_EVENT_TYPES,
    type ProcurementEventType,
} from "@/lib/procurement";

const { model, models, Schema } = mongoose;

const procurementEventSchema = new Schema(
    {
        runId: { type: Schema.Types.ObjectId, required: true },
        seq: { type: Number, required: true },
        at: { type: Date, default: () => new Date() },
        type: { type: String, enum: PROCUREMENT_EVENT_TYPES, required: true },
        threadId: Schema.Types.ObjectId,
        data: { type: Schema.Types.Mixed, default: {} },
    },
    { collection: "procurement_events" },
);
procurementEventSchema.index({ runId: 1, seq: 1 }, { unique: true });

export interface ProcurementEventDoc {
    _id: Types.ObjectId;
    runId: Types.ObjectId;
    seq: number;
    at: Date;
    type: ProcurementEventType;
    threadId?: Types.ObjectId;
    data: Record<string, unknown>;
}

export const ProcurementEvent =
    models.ProcurementEvent ??
    model("ProcurementEvent", procurementEventSchema);
