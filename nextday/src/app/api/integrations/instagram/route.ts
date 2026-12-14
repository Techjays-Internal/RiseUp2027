import { handle } from "@server/http/handler";
import { requireApiUser } from "@server/services/auth.service";
import {
    disconnectInstagram,
    getInstagramStatus,
} from "@server/services/instagram.service";
import { NextResponse } from "next/server";
import type { InstagramStatus } from "@/lib/api-types";

export const GET = handle(async () => {
    const user = await requireApiUser();
    return NextResponse.json<InstagramStatus>(
        await getInstagramStatus(user.id),
        {
            headers: { "Cache-Control": "no-store" },
        },
    );
});

export const DELETE = handle(async () => {
    const user = await requireApiUser();
    await disconnectInstagram(user.id);
    return new Response(null, { status: 204 });
});
