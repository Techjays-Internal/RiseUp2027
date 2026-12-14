import "server-only";
import mongoose, { type Types } from "mongoose";
import type { PurchaseLine } from "@/lib/procurement";

const { model, models, Schema } = mongoose;

export const purchaseLineSchema = new Schema(
    {
        item: { type: String, required: true },
        quantity: { type: Number, required: true },
        unit: String,
        notes: String,
    },
    { _id: false },
);

const purchaseListSchema = new Schema(
    {
        userId: { type: Schema.Types.ObjectId, required: true },
        filename: { type: String, required: true },
        lines: { type: [purchaseLineSchema], default: [] },
        warnings: { type: [String], default: [] },
    },
    { timestamps: true, collection: "purchase_lists" },
);
purchaseListSchema.index({ userId: 1, createdAt: -1 });

export interface PurchaseListDoc {
    _id: Types.ObjectId;
    userId: Types.ObjectId;
    filename: string;
    lines: PurchaseLine[];
    warnings: string[];
    createdAt: Date;
}

export const PurchaseList =
    models.PurchaseList ?? model("PurchaseList", purchaseListSchema);
