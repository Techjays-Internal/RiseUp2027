import { HttpError } from "@server/http/errors";
import { handle } from "@server/http/handler";
import { requireApiUser } from "@server/services/auth.service";
import { chartImage } from "@server/services/chat.service";

export const GET = handle(
    async (_request: Request, { params }: RouteContext<"/api/charts/[id]">) => {
        const user = await requireApiUser();
        const { id } = await params;
        const png = await chartImage(user.id, id);
        if (!png)
            throw new HttpError(
                404,
                "not_found",
                "This chart doesn't exist or was deleted.",
            );
        return new Response(new Uint8Array(png), {
            headers: {
                "Content-Type": "image/png",
                "Cache-Control": "private, max-age=86400",
            },
        });
    },
);
