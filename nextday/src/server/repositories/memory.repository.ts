import "server-only";
import { connectDb } from "@server/db/connection";
import { Memory, type MemoryDoc } from "@server/models/memory.model";
import { isObjectId, toObjectId } from "@server/utils/object-id";

export interface MemoryRecord {
    id: string;
    content: string;
    category: string;
}

export interface MemoryRepository {
    listByUser(userId: string, limit?: number): Promise<MemoryRecord[]>;
    create(
        userId: string,
        memory: { content: string; category: string; source: string },
    ): Promise<MemoryRecord>;
    delete(userId: string, memoryId: string): Promise<boolean>;
}

const toRecord = (
    m: Pick<MemoryDoc, "_id" | "content" | "category">,
): MemoryRecord => ({
    id: String(m._id),
    content: m.content,
    category: m.category,
});

export const memoryRepository: MemoryRepository = {
    async listByUser(userId, limit = 50) {
        await connectDb();
        const docs = await Memory.find({ userId: toObjectId(userId) })
            .sort({ createdAt: 1 })
            .limit(limit)
            .lean<MemoryDoc[]>();
        return docs.map(toRecord);
    },

    async create(userId, memory) {
        await connectDb();
        const doc = await Memory.create({
            userId: toObjectId(userId),
            ...memory,
        });
        return toRecord(doc);
    },

    async delete(userId, memoryId) {
        if (!isObjectId(memoryId)) return false;
        await connectDb();
        const { deletedCount } = await Memory.deleteOne({
            _id: memoryId,
            userId: toObjectId(userId),
        });
        return deletedCount > 0;
    },
};
