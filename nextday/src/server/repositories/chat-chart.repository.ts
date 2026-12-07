import "server-only";
import { connectDb } from "@server/db/connection";
import { ChatChart, type ChatChartDoc } from "@server/models/chat-chart.model";
import { isObjectId, toObjectId } from "@server/utils/object-id";

export const chatChartRepository = {
    async create(userId: string, sessionId: string, png: Buffer) {
        await connectDb();
        const doc = await ChatChart.create({
            userId: toObjectId(userId),
            sessionId,
            png,
        });
        return String(doc._id);
    },

    async findForUser(userId: string, chartId: string) {
        if (!isObjectId(chartId)) return null;
        await connectDb();
        return ChatChart.findOne({
            _id: toObjectId(chartId),
            userId: toObjectId(userId),
        }).lean<ChatChartDoc>();
    },

    async deleteForSession(userId: string, sessionId: string) {
        await connectDb();
        await ChatChart.deleteMany({ userId: toObjectId(userId), sessionId });
    },
};
