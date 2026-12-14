import { handle } from "@server/http/handler";
import { parseJson } from "@server/http/parse";
import { requireApiUser } from "@server/services/auth.service";
import { orderAction } from "@server/services/marketplace.service";
import { NextResponse } from "next/server";
import { orderActionSchema } from "@/lib/validation/procurement";

export const POST = handle(
    async (
        request: Request,
        { params }: RouteContext<"/api/seller/orders/[id]/action">,
    ) => {
        const user = await requireApiUser();
        const { id } = await params;
        const { action } = await parseJson(request, orderActionSchema);
        return NextResponse.json(
            { order: await orderAction(user.id, id, action) },
            { headers: { "Cache-Control": "no-store" } },
        );
    },
);
