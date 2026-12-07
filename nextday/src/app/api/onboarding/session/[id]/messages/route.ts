import { handle } from "@server/http/handler";
import { parseJson } from "@server/http/parse";
import { rateLimit } from "@server/http/rate-limit";
import { requireApiUser } from "@server/services/auth.service";
import { sendMessage } from "@server/services/onboarding.service";
import { NextResponse } from "next/server";
import type { OnboardingTurnResponse } from "@/lib/api-types";
import { chatMessageSchema } from "@/lib/validation/business";

export const POST = handle(
    async (
        request: Request,
        { params }: RouteContext<"/api/onboarding/session/[id]/messages">,
    ) => {
        const user = await requireApiUser();
        rateLimit(`onboarding:${user.id}`, {
            limit: 40,
            windowMs: 10 * 60_000,
        });

        const { id } = await params;
        const { content } = await parseJson(request, chatMessageSchema);
        return NextResponse.json<OnboardingTurnResponse>(
            await sendMessage(user.id, id, content),
            {
                headers: { "Cache-Control": "no-store" },
            },
        );
    },
);
