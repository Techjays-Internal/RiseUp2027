import { handle } from "@server/http/handler";
import { requireApiUser } from "@server/services/auth.service";
import { getCampaign } from "@server/services/campaign.service";
import { NextResponse } from "next/server";
import type { CampaignDetail } from "@/lib/api-types";

export const GET = handle(
    async (
        _request: Request,
        { params }: RouteContext<"/api/campaigns/[id]">,
    ) => {
        const user = await requireApiUser();
        const { id } = await params;
        return NextResponse.json<CampaignDetail>(
            await getCampaign(user.id, id),
            {
                headers: { "Cache-Control": "no-store" },
            },
        );
    },
);
