import { handle } from "@server/http/handler";
import { parseJson } from "@server/http/parse";
import { requireApiUser } from "@server/services/auth.service";
import { rateReply } from "@server/services/chat.service";
import { replyFeedbackSchema } from "@/lib/validation/business";

export const POST = handle(
    async (
        request: Request,
        { params }: RouteContext<"/api/chats/[id]/feedback">,
    ) => {
        const user = await requireApiUser();
        const { id } = await params;
        await rateReply(
            user.id,
            id,
            await parseJson(request, replyFeedbackSchema),
        );
        return new Response(null, { status: 204 });
    },
);
