import "server-only";
import { HttpError } from "@server/http/errors";
import { toNotification } from "@server/mappers/campaign.mapper";
import type { NotificationDoc } from "@server/models/notification.model";
import { publishLive } from "@server/realtime/bus";
import { notificationRepository as notifications } from "@server/repositories/notification.repository";
import type { NotificationListResponse } from "@/lib/api-types";

export async function listNotifications(
    userId: string,
): Promise<NotificationListResponse> {
    const [items, unread] = await Promise.all([
        notifications.listByUser(userId),
        notifications.countUnread(userId),
    ]);
    return { notifications: items.map(toNotification), unread };
}

export async function dismissNotification(
    userId: string,
    notificationId: string,
) {
    if (!(await notifications.deleteForUser(notificationId, userId))) {
        throw new HttpError(
            404,
            "not_found",
            "This notification no longer exists.",
        );
    }
    return { unread: await notifications.countUnread(userId) };
}

export async function markNotificationsRead(userId: string) {
    await notifications.markAllRead(userId);
}

export async function notify(
    userId: string,
    input: Pick<NotificationDoc, "tone" | "title" | "body" | "href">,
) {
    try {
        const doc = await notifications.create(userId, input);
        publishLive(userId, {
            type: "notification",
            notification: toNotification(doc),
            unread: await notifications.countUnread(userId),
        });
    } catch (error) {
        console.error("[notify] failed:", (error as Error).message);
    }
}
