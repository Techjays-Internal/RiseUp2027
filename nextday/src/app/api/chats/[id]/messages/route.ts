import { handle } from "@server/http/handler";
import { parseJson } from "@server/http/parse";
import { rateLimit } from "@server/http/rate-limit";
import { requireApiUser } from "@server/services/auth.service";
import { sendChatMessage } from "@server/services/chat-turn.service";
import { NextResponse } from "next/server";
import type { ChatTurnResponse } from "@/lib/api-types";
import { chatMessageSchema } from "@/lib/validation/business";

export const POST = handle(
    async (
        request: Request,
        { params }: RouteContext<"/api/chats/[id]/messages">,
    ) => {
        const user = await requireApiUser();
        rateLimit(`chat:${user.id}`, { limit: 60, windowMs: 10 * 60_000 });
        const { id } = await params;
        const { content, datasetIds } = await parseJson(
            request,
            chatMessageSchema,
        );
        return NextResponse.json<ChatTurnResponse>(
            await sendChatMessage(user.id, id, content, datasetIds),
            {
                headers: { "Cache-Control": "no-store" },
            },
        );
    },
);
