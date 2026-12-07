import { handle } from "@server/http/handler";
import { parseJson } from "@server/http/parse";
import { rateLimit } from "@server/http/rate-limit";
import { setSessionCookie } from "@server/security/session";
import { signIn } from "@server/services/auth.service";
import { clientIp } from "@server/utils/request";
import { NextResponse } from "next/server";
import type { AuthResponse } from "@/lib/api-types";
import { signInSchema } from "@/lib/validation/auth";

export const POST = handle(async (request: Request) => {
    const input = await parseJson(request, signInSchema);
    rateLimit(`sign-in:ip:${clientIp(request)}`, {
        limit: 30,
        windowMs: 15 * 60_000,
    });
    rateLimit(`sign-in:email:${input.email}`, {
        limit: 10,
        windowMs: 15 * 60_000,
    });

    const user = await signIn(input);
    await setSessionCookie(user.id);
    return NextResponse.json<AuthResponse>(
        { user },
        { headers: { "Cache-Control": "no-store" } },
    );
});
