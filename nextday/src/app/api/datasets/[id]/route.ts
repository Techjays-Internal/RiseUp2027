import { handle } from "@server/http/handler";
import { requireApiUser } from "@server/services/auth.service";
import { deleteDataset } from "@server/services/dataset.service";

export const DELETE = handle(
    async (
        _request: Request,
        { params }: RouteContext<"/api/datasets/[id]">,
    ) => {
        const user = await requireApiUser();
        const { id } = await params;
        await deleteDataset(user.id, id);
        return new Response(null, { status: 204 });
    },
);
