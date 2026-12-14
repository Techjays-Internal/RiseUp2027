import { handle } from "@server/http/handler";
import { requireApiUser } from "@server/services/auth.service";
import { listCampaigns } from "@server/services/campaign.service";
import { NextResponse } from "next/server";
import type { CampaignListResponse } from "@/lib/api-types";

export const GET = handle(async () => {
    const user = await requireApiUser();
    return NextResponse.json<CampaignListResponse>(
        { campaigns: await listCampaigns(user.id) },
        { headers: { "Cache-Control": "no-store" } },
    );
});
