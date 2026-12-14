import { handle } from "@server/http/handler";
import { rateLimit } from "@server/http/rate-limit";
import { requireApiUser } from "@server/services/auth.service";
import { startInstagramConnect } from "@server/services/instagram.service";
import { NextResponse } from "next/server";

export const POST = handle(async () => {
    const user = await requireApiUser();
    rateLimit(`instagram-connect:${user.id}`, {
        limit: 10,
        windowMs: 10 * 60_000,
    });
    return NextResponse.json<{ redirectUrl: string }>(
        await startInstagramConnect(user.id),
        {
            headers: { "Cache-Control": "no-store" },
        },
    );
});
