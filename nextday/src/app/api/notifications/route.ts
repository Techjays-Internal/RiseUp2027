import { handle } from "@server/http/handler";
import { requireApiUser } from "@server/services/auth.service";
import { listNotifications } from "@server/services/notification.service";
import { NextResponse } from "next/server";
import type { NotificationListResponse } from "@/lib/api-types";

export const GET = handle(async () => {
    const user = await requireApiUser();
    return NextResponse.json<NotificationListResponse>(
        await listNotifications(user.id),
        {
            headers: { "Cache-Control": "no-store" },
        },
    );
});
