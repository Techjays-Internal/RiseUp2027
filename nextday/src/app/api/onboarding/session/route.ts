import { handle } from "@server/http/handler";
import { parseJson } from "@server/http/parse";
import { requireApiUser } from "@server/services/auth.service";
import { startSession } from "@server/services/onboarding.service";
import { NextResponse } from "next/server";
import { z } from "zod";
import type { OnboardingState } from "@/lib/api-types";

const bodySchema = z.object({ restart: z.boolean().default(false) });

export const POST = handle(async (request: Request) => {
    const user = await requireApiUser();
    const { restart } = await parseJson(request, bodySchema);
    return NextResponse.json<OnboardingState>(
        await startSession(user.id, restart),
        {
            headers: { "Cache-Control": "no-store" },
        },
    );
});
