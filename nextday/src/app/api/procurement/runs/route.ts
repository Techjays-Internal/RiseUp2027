import { handle } from "@server/http/handler";
import { parseJson } from "@server/http/parse";
import { requireApiUser } from "@server/services/auth.service";
import { listRuns, startRun } from "@server/services/marketplace.service";
import { NextResponse } from "next/server";
import { startRunSchema } from "@/lib/validation/procurement";

export const GET = handle(async () => {
    const user = await requireApiUser();
    return NextResponse.json(
        { runs: await listRuns(user.id) },
        { headers: { "Cache-Control": "no-store" } },
    );
});

export const POST = handle(async (request: Request) => {
    const user = await requireApiUser();
    const { list_id } = await parseJson(request, startRunSchema);
    return NextResponse.json(await startRun(user.id, list_id), {
        status: 202,
        headers: { "Cache-Control": "no-store" },
    });
});
