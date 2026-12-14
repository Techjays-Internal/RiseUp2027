import "server-only";
import { connectDb } from "@server/db/connection";
import {
    ForecastRecord,
    type ForecastRecordDoc,
} from "@server/models/forecast-record.model";
import { toObjectId } from "@server/utils/object-id";

export type NewForecastRecord = Omit<
    ForecastRecordDoc,
    "_id" | "userId" | "updatedAt"
>;

export const forecastRecordRepository = {
    async upsertMany(userId: string, records: NewForecastRecord[]) {
        if (!records.length) return;
        await connectDb();
        const owner = toObjectId(userId);
        await ForecastRecord.bulkWrite(
            records.map((r) => ({
                updateOne: {
                    filter: { userId: owner, itemKey: r.itemKey, date: r.date },
                    update: { $set: { ...r, userId: owner } },
                    upsert: true,
                },
            })),
            { ordered: false },
        );
    },

    async listForUser(userId: string, limit = 3000) {
        await connectDb();
        return ForecastRecord.find({ userId: toObjectId(userId) })
            .sort({ date: -1 })
            .limit(limit)
            .lean<ForecastRecordDoc[]>();
    },
};
