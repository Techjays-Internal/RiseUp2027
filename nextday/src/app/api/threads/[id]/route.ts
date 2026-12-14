import { handle } from "@server/http/handler";
import { requireApiUser } from "@server/services/auth.service";
import { getThread } from "@server/services/marketplace.service";
import { NextResponse } from "next/server";

export const GET = handle(
    async (
        _request: Request,
        { params }: RouteContext<"/api/threads/[id]">,
    ) => {
        const user = await requireApiUser();
        const { id } = await params;
        return NextResponse.json(await getThread(user.id, id), {
            headers: { "Cache-Control": "no-store" },
        });
    },
);
