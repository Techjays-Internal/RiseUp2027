import "server-only";
import type { NewThread, RunUpdate } from "@procurement/ports";
import { connectDb } from "@server/db/connection";
import {
    NegotiationThread,
    type NegotiationThreadDoc,
} from "@server/models/negotiation-thread.model";
import {
    ProcurementEvent,
    type ProcurementEventDoc,
} from "@server/models/procurement-event.model";
import {
    ProcurementRun,
    type ProcurementRunDoc,
} from "@server/models/procurement-run.model";
import {
    PurchaseList,
    type PurchaseListDoc,
} from "@server/models/purchase-list.model";
import { isObjectId, toObjectId } from "@server/utils/object-id";
import type {
    ProcurementEventType,
    PurchaseLine,
    QuoteLine,
    ThreadMessage,
    ThreadStatus,
} from "@/lib/procurement";

export const procurementRepository = {
    async createList(
        userId: string,
        list: { filename: string; lines: PurchaseLine[]; warnings: string[] },
    ) {
        await connectDb();
        const doc = await PurchaseList.create({
            ...list,
            userId: toObjectId(userId),
        });
        return doc.toObject() as PurchaseListDoc;
    },

    async getList(userId: string, listId: string) {
        if (!isObjectId(listId)) return null;
        await connectDb();
        return PurchaseList.findOne({
            _id: toObjectId(listId),
            userId: toObjectId(userId),
        }).lean<PurchaseListDoc>();
    },

    async listsForUser(userId: string, limit = 30) {
        await connectDb();
        return PurchaseList.find({ userId: toObjectId(userId) })
            .sort({ createdAt: -1 })
            .limit(limit)
            .lean<PurchaseListDoc[]>();
    },

    async createRun(run: {
        buyerId: string;
        list: PurchaseListDoc;
        chatSessionId?: string;
    }) {
        await connectDb();
        const doc = await ProcurementRun.create({
            buyerId: toObjectId(run.buyerId),
            listId: run.list._id,
            listFilename: run.list.filename,
            lines: run.list.lines,
            chatSessionId:
                run.chatSessionId && isObjectId(run.chatSessionId)
                    ? toObjectId(run.chatSessionId)
                    : undefined,
        });
        return doc.toObject() as ProcurementRunDoc;
    },

    async getRun(runId: string) {
        if (!isObjectId(runId)) return null;
        await connectDb();
        return ProcurementRun.findById(runId).lean<ProcurementRunDoc>();
    },

    async getRunForBuyer(buyerId: string, runId: string) {
        if (!isObjectId(runId)) return null;
        await connectDb();
        return ProcurementRun.findOne({
            _id: toObjectId(runId),
            buyerId: toObjectId(buyerId),
        }).lean<ProcurementRunDoc>();
    },

    async runsForBuyer(buyerId: string, limit = 30) {
        await connectDb();
        return ProcurementRun.find({ buyerId: toObjectId(buyerId) })
            .sort({ createdAt: -1 })
            .limit(limit)
            .lean<ProcurementRunDoc[]>();
    },

    async updateRun(runId: string, fields: RunUpdate) {
        await connectDb();
        const { sellerIds, orderIds, ...rest } = fields;
        await ProcurementRun.updateOne(
            { _id: toObjectId(runId) },
            {
                $set: {
                    ...rest,
                    ...(sellerIds
                        ? { sellerIds: sellerIds.map(toObjectId) }
                        : {}),
                    ...(orderIds ? { orderIds: orderIds.map(toObjectId) } : {}),
                },
            },
        );
    },

    async failRunning(reason: string) {
        await connectDb();
        const result = await ProcurementRun.updateMany(
            { status: "running" },
            {
                $set: {
                    status: "failed",
                    error: reason,
                    finishedAt: new Date(),
                },
            },
        );
        return result.modifiedCount;
    },

    async createThread(thread: NewThread) {
        await connectDb();
        const doc = await NegotiationThread.create({
            runId: toObjectId(thread.runId),
            buyerId: toObjectId(thread.buyerId),
            sellerId: toObjectId(thread.sellerId),
            buyerName: thread.buyerName,
            sellerName: thread.sellerName,
        });
        return String(doc._id);
    },

    async getThread(threadId: string) {
        if (!isObjectId(threadId)) return null;
        await connectDb();
        return NegotiationThread.findById(
            threadId,
        ).lean<NegotiationThreadDoc>();
    },

    async threadsForRun(runId: string) {
        await connectDb();
        return NegotiationThread.find({ runId: toObjectId(runId) })
            .sort({ sellerName: 1 })
            .lean<NegotiationThreadDoc[]>();
    },

    async threadsForSeller(sellerId: string, limit = 50) {
        await connectDb();
        return NegotiationThread.find({ sellerId: toObjectId(sellerId) })
            .sort({ createdAt: -1 })
            .limit(limit)
            .lean<NegotiationThreadDoc[]>();
    },

    async addMessage(threadId: string, message: ThreadMessage) {
        await connectDb();
        await NegotiationThread.updateOne(
            { _id: toObjectId(threadId) },
            { $push: { messages: message } },
        );
    },

    async updateThread(
        threadId: string,
        fields: { status?: ThreadStatus; quote?: QuoteLine[] },
    ) {
        await connectDb();
        await NegotiationThread.updateOne(
            { _id: toObjectId(threadId) },
            { $set: fields },
        );
    },

    async insertEvent(event: {
        runId: string;
        type: ProcurementEventType;
        threadId?: string;
        data: Record<string, unknown>;
    }) {
        await connectDb();
        const run = await ProcurementRun.findByIdAndUpdate(
            event.runId,
            { $inc: { eventSeq: 1 } },
            {
                returnDocument: "after",
                projection: { eventSeq: 1, buyerId: 1 },
            },
        ).lean<Pick<ProcurementRunDoc, "eventSeq" | "buyerId">>();
        if (!run) return null;
        const doc = await ProcurementEvent.create({
            runId: toObjectId(event.runId),
            seq: run.eventSeq,
            type: event.type,
            threadId: event.threadId ? toObjectId(event.threadId) : undefined,
            data: event.data,
        });
        return {
            event: doc.toObject() as ProcurementEventDoc,
            buyerId: String(run.buyerId),
        };
    },

    async eventsForRun(runId: string, threadIds?: string[]) {
        await connectDb();
        const filter: Record<string, unknown> = { runId: toObjectId(runId) };
        if (threadIds) {
            filter.$or = [
                { threadId: { $in: threadIds.map(toObjectId) } },
                { type: { $in: ["run_completed", "run_failed"] } },
            ];
        }
        return ProcurementEvent.find(filter)
            .sort({ seq: 1 })
            .lean<ProcurementEventDoc[]>();
    },
};
