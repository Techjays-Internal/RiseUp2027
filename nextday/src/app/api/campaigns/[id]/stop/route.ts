import { handle } from "@server/http/handler";
import { requireApiUser } from "@server/services/auth.service";
import { stopCampaign } from "@server/services/campaign-publish.service";
import { NextResponse } from "next/server";

export const POST = handle(
    async (
        _request: Request,
        { params }: RouteContext<"/api/campaigns/[id]/stop">,
    ) => {
        const user = await requireApiUser();
        const { id } = await params;
        return NextResponse.json(
            { campaign: await stopCampaign(user.id, id) },
            { status: 202, headers: { "Cache-Control": "no-store" } },
        );
    },
);
