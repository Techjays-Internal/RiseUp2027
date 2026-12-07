import { handle } from "@server/http/handler";
import { requireApiUser } from "@server/services/auth.service";
import { dismissNotification } from "@server/services/notification.service";
import { NextResponse } from "next/server";

export const DELETE = handle(
    async (
        _request: Request,
        { params }: RouteContext<"/api/notifications/[id]">,
    ) => {
        const user = await requireApiUser();
        const { id } = await params;
        return NextResponse.json(await dismissNotification(user.id, id), {
            headers: { "Cache-Control": "no-store" },
        });
    },
);
