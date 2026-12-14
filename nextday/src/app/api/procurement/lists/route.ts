import { handle } from "@server/http/handler";
import { parseUpload } from "@server/http/parse";
import { requireApiUser } from "@server/services/auth.service";
import {
    listPurchaseLists,
    uploadPurchaseList,
} from "@server/services/marketplace.service";
import { NextResponse } from "next/server";

export const GET = handle(async () => {
    const user = await requireApiUser();
    return NextResponse.json(
        { lists: await listPurchaseLists(user.id) },
        { headers: { "Cache-Control": "no-store" } },
    );
});

export const POST = handle(async (request: Request) => {
    const user = await requireApiUser();
    return NextResponse.json(
        { list: await uploadPurchaseList(user.id, await parseUpload(request)) },
        { status: 201, headers: { "Cache-Control": "no-store" } },
    );
});
