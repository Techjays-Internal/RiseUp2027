import { handle } from "@server/http/handler";
import { parseJson } from "@server/http/parse";
import { rateLimit } from "@server/http/rate-limit";
import { requireApiUser } from "@server/services/auth.service";
import { approveCampaignPost } from "@server/services/campaign-publish.service";
import { NextResponse } from "next/server";
import { approvePostSchema } from "@/lib/validation/business";

export const POST = handle(
    async (
        request: Request,
        { params }: RouteContext<"/api/campaigns/[id]/approve">,
    ) => {
        const user = await requireApiUser();
        rateLimit(`campaign-approve:${user.id}`, {
            limit: 20,
            windowMs: 10 * 60_000,
        });
        const { id } = await params;
        const { postId } = await parseJson(request, approvePostSchema);
        return NextResponse.json(
            { campaign: await approveCampaignPost(user.id, id, postId) },
            { status: 202, headers: { "Cache-Control": "no-store" } },
        );
    },
);
