import { handle } from "@server/http/handler";
import { rateLimit } from "@server/http/rate-limit";
import { requireApiUser } from "@server/services/auth.service";
import { createChat, listChats } from "@server/services/chat.service";
import { NextResponse } from "next/server";
import type { ChatDetail, ChatListResponse } from "@/lib/api-types";

const NO_STORE = { "Cache-Control": "no-store" };

export const GET = handle(async () => {
    const user = await requireApiUser();
    return NextResponse.json<ChatListResponse>(
        { sessions: await listChats(user.id) },
        { headers: NO_STORE },
    );
});

export const POST = handle(async () => {
    const user = await requireApiUser();
    rateLimit(`chat-create:${user.id}`, { limit: 30, windowMs: 10 * 60_000 });
    return NextResponse.json<ChatDetail>(await createChat(user.id), {
        status: 201,
        headers: NO_STORE,
    });
});
