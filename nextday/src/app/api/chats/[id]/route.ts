import { handle } from "@server/http/handler";
import { requireApiUser } from "@server/services/auth.service";
import { deleteChat, getChat } from "@server/services/chat.service";
import { NextResponse } from "next/server";
import type { ChatDetail } from "@/lib/api-types";

type Context = RouteContext<"/api/chats/[id]">;

export const GET = handle(async (_request: Request, { params }: Context) => {
    const user = await requireApiUser();
    const { id } = await params;
    return NextResponse.json<ChatDetail>(await getChat(user.id, id), {
        headers: { "Cache-Control": "no-store" },
    });
});

export const DELETE = handle(async (_request: Request, { params }: Context) => {
    const user = await requireApiUser();
    const { id } = await params;
    await deleteChat(user.id, id);
    return new Response(null, { status: 204 });
});
