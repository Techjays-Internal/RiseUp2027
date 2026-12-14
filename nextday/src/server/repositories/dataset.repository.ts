import "server-only";
import { connectDb } from "@server/db/connection";
import {
    Dataset,
    type DatasetDoc,
    type DatasetMeta,
} from "@server/models/dataset.model";
import { isObjectId, toObjectId } from "@server/utils/object-id";

const META = { dates: 0, series: 0 } as const;

export const datasetRepository = {
    async create(
        userId: string,
        dataset: Omit<DatasetDoc, "_id" | "userId" | "createdAt">,
    ) {
        await connectDb();
        const doc = await Dataset.create({
            ...dataset,
            userId: toObjectId(userId),
        });
        return doc.toObject() as DatasetDoc;
    },

    async listMeta(userId: string, limit = 30) {
        await connectDb();
        return Dataset.find({ userId: toObjectId(userId) }, META)
            .sort({ createdAt: -1 })
            .limit(limit)
            .lean<DatasetMeta[]>();
    },

    async findMany(userId: string, ids: string[]) {
        const valid = ids.filter(isObjectId);
        if (!valid.length) return [];
        await connectDb();
        return Dataset.find({
            _id: { $in: valid.map(toObjectId) },
            userId: toObjectId(userId),
        }).lean<DatasetDoc[]>();
    },

    async findForUser(userId: string, datasetId: string) {
        if (!isObjectId(datasetId)) return null;
        await connectDb();
        return Dataset.findOne({
            _id: toObjectId(datasetId),
            userId: toObjectId(userId),
        }).lean<DatasetDoc>();
    },

    async listFull(userId: string, limit = 30) {
        await connectDb();
        return Dataset.find({ userId: toObjectId(userId) })
            .sort({ createdAt: -1 })
            .limit(limit)
            .lean<DatasetDoc[]>();
    },

    async countForUser(userId: string) {
        await connectDb();
        return Dataset.countDocuments({ userId: toObjectId(userId) });
    },

    async deleteForUser(userId: string, datasetId: string) {
        if (!isObjectId(datasetId)) return false;
        await connectDb();
        const { deletedCount } = await Dataset.deleteOne({
            _id: toObjectId(datasetId),
            userId: toObjectId(userId),
        });
        return deletedCount > 0;
    },
};
