import { handle } from "@server/http/handler";
import { parseUpload } from "@server/http/parse";
import { rateLimit } from "@server/http/rate-limit";
import { requireApiUser } from "@server/services/auth.service";
import { listDatasets, uploadDataset } from "@server/services/dataset.service";
import { NextResponse } from "next/server";

export const GET = handle(async () => {
    const user = await requireApiUser();
    return NextResponse.json(
        { datasets: await listDatasets(user.id) },
        { headers: { "Cache-Control": "no-store" } },
    );
});

export const POST = handle(async (request: Request) => {
    const user = await requireApiUser();
    rateLimit(`datasets:${user.id}`, { limit: 30, windowMs: 10 * 60_000 });
    const { filename, content } = await parseUpload(request);
    return NextResponse.json(
        { dataset: await uploadDataset(user.id, filename, content) },
        { status: 201, headers: { "Cache-Control": "no-store" } },
    );
});
