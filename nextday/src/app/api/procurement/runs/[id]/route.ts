import { handle } from "@server/http/handler";
import { requireApiUser } from "@server/services/auth.service";
import { getRun } from "@server/services/marketplace.service";
import { NextResponse } from "next/server";

export const GET = handle(
    async (
        _request: Request,
        { params }: RouteContext<"/api/procurement/runs/[id]">,
    ) => {
        const user = await requireApiUser();
        const { id } = await params;
        return NextResponse.json(
            { run: await getRun(user.id, id) },
            { headers: { "Cache-Control": "no-store" } },
        );
    },
);
