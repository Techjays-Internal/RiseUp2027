import "server-only";
import type { NewOrder } from "@procurement/ports";
import { connectDb } from "@server/db/connection";
import { Order, type OrderDoc } from "@server/models/order.model";
import { isObjectId, toObjectId } from "@server/utils/object-id";
import type { OrderStatus } from "@/lib/procurement";

export const orderRepository = {
    async create(order: NewOrder) {
        await connectDb();
        const doc = await Order.create({
            ...order,
            runId: toObjectId(order.runId),
            buyerId: toObjectId(order.buyerId),
            sellerId: toObjectId(order.sellerId),
        });
        return String(doc._id);
    },

    async getForUser(userId: string, orderId: string) {
        if (!isObjectId(orderId)) return null;
        await connectDb();
        const uid = toObjectId(userId);
        return Order.findOne({
            _id: toObjectId(orderId),
            $or: [{ buyerId: uid }, { sellerId: uid }],
        }).lean<OrderDoc>();
    },

    async forBuyer(buyerId: string, limit = 50) {
        await connectDb();
        return Order.find({ buyerId: toObjectId(buyerId) })
            .sort({ createdAt: -1 })
            .limit(limit)
            .lean<OrderDoc[]>();
    },

    async forSeller(sellerId: string, limit = 50) {
        await connectDb();
        return Order.find({ sellerId: toObjectId(sellerId) })
            .sort({ createdAt: -1 })
            .limit(limit)
            .lean<OrderDoc[]>();
    },

    async byIds(ids: string[]) {
        if (!ids.length) return [];
        await connectDb();
        return Order.find({ _id: { $in: ids.map(toObjectId) } })
            .sort({ createdAt: 1 })
            .lean<OrderDoc[]>();
    },

    async setStatus(orderId: string, from: OrderStatus[], status: OrderStatus) {
        await connectDb();
        return Order.findOneAndUpdate(
            { _id: toObjectId(orderId), status: { $in: from } },
            { $set: { status } },
            { returnDocument: "after" },
        ).lean<OrderDoc>();
    },
};
