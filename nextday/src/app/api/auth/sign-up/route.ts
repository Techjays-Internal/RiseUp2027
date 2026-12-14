import { handle } from "@server/http/handler";
import { parseJson } from "@server/http/parse";
import { rateLimit } from "@server/http/rate-limit";
import { setSessionCookie } from "@server/security/session";
import { signUp } from "@server/services/auth.service";
import { clientIp } from "@server/utils/request";
import { NextResponse } from "next/server";
import type { AuthResponse } from "@/lib/api-types";
import { signUpSchema } from "@/lib/validation/auth";

export const POST = handle(async (request: Request) => {
    rateLimit(`sign-up:ip:${clientIp(request)}`, {
        limit: 10,
        windowMs: 60 * 60_000,
    });
    const input = await parseJson(request, signUpSchema);

    const user = await signUp(input);
    await setSessionCookie(user.id);
    return NextResponse.json<AuthResponse>(
        { user },
        { status: 201, headers: { "Cache-Control": "no-store" } },
    );
});
