import { handle } from "@server/http/handler";
import { requireApiUser } from "@server/services/auth.service";
import { NextResponse } from "next/server";
import type { AuthResponse } from "@/lib/api-types";

export const GET = handle(async () => {
    const user = await requireApiUser();
    return NextResponse.json<AuthResponse>(
        { user },
        { headers: { "Cache-Control": "no-store" } },
    );
});
