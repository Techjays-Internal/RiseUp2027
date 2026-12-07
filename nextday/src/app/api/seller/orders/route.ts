import { handle } from "@server/http/handler";
import { requireApiUser } from "@server/services/auth.service";
import { sellerOrders } from "@server/services/marketplace.service";
import { NextResponse } from "next/server";

export const GET = handle(async () => {
    const user = await requireApiUser();
    return NextResponse.json(
        { orders: await sellerOrders(user.id) },
        { headers: { "Cache-Control": "no-store" } },
    );
});
