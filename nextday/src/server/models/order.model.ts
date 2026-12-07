import "server-only";
import mongoose, { type Types } from "mongoose";
import {
    ORDER_STATUSES,
    type OrderLine,
    type OrderStatus,
} from "@/lib/procurement";

const { model, models, Schema } = mongoose;

const orderSchema = new Schema(
    {
        runId: Schema.Types.ObjectId,
        buyerId: { type: Schema.Types.ObjectId, required: true },
        sellerId: { type: Schema.Types.ObjectId, required: true },
        buyerName: { type: String, required: true },
        sellerName: { type: String, required: true },
        lines: { type: [Schema.Types.Mixed], default: [] },
        total: { type: Number, required: true },
        status: { type: String, enum: ORDER_STATUSES, default: "placed" },
    },
    { timestamps: true, collection: "orders" },
);
orderSchema.index({ buyerId: 1, createdAt: -1 });
orderSchema.index({ sellerId: 1, createdAt: -1 });

export interface OrderDoc {
    _id: Types.ObjectId;
    runId?: Types.ObjectId;
    buyerId: Types.ObjectId;
    sellerId: Types.ObjectId;
    buyerName: string;
    sellerName: string;
    lines: OrderLine[];
    total: number;
    status: OrderStatus;
    createdAt: Date;
    updatedAt: Date;
}

export const Order = models.Order ?? model("Order", orderSchema);
