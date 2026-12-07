import { handle } from "@server/http/handler";
import { parseUpload } from "@server/http/parse";
import { requireApiUser } from "@server/services/auth.service";
import {
    getCatalog,
    uploadCatalog,
} from "@server/services/marketplace.service";
import { NextResponse } from "next/server";

export const GET = handle(async () => {
    const user = await requireApiUser();
    return NextResponse.json(await getCatalog(user.id), {
        headers: { "Cache-Control": "no-store" },
    });
});

export const POST = handle(async (request: Request) => {
    const user = await requireApiUser();
    return NextResponse.json(
        await uploadCatalog(user.id, await parseUpload(request)),
        { headers: { "Cache-Control": "no-store" } },
    );
});
