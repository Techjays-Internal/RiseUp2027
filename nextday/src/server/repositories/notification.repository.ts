import "server-only";
import { connectDb } from "@server/db/connection";
import {
    Notification,
    type NotificationDoc,
} from "@server/models/notification.model";
import { isObjectId, toObjectId } from "@server/utils/object-id";

export const notificationRepository = {
    async create(
        userId: string,
        input: Pick<NotificationDoc, "tone" | "title" | "body" | "href">,
    ) {
        await connectDb();
        const doc = await Notification.create({
            ...input,
            userId: toObjectId(userId),
        });
        return doc.toObject() as NotificationDoc;
    },

    async listByUser(userId: string, limit = 20) {
        await connectDb();
        return Notification.find({ userId: toObjectId(userId) })
            .sort({ createdAt: -1 })
            .limit(limit)
            .lean<NotificationDoc[]>();
    },

    async countUnread(userId: string) {
        await connectDb();
        return Notification.countDocuments({
            userId: toObjectId(userId),
            readAt: { $exists: false },
        });
    },

    async deleteForUser(notificationId: string, userId: string) {
        if (!isObjectId(notificationId)) return false;
        await connectDb();
        const result = await Notification.deleteOne({
            _id: toObjectId(notificationId),
            userId: toObjectId(userId),
        });
        return result.deletedCount === 1;
    },

    async markAllRead(userId: string) {
        await connectDb();
        await Notification.updateMany(
            { userId: toObjectId(userId), readAt: { $exists: false } },
            { $set: { readAt: new Date() } },
        );
    },
};
