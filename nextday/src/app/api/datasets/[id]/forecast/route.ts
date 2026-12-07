import { handle } from "@server/http/handler";
import { rateLimit } from "@server/http/rate-limit";
import { requireApiUser } from "@server/services/auth.service";
import { datasetForecast } from "@server/services/dataset.service";
import { NextResponse } from "next/server";
import type { DatasetForecastView } from "@/lib/datasets";

export const GET = handle(
    async (
        _request: Request,
        { params }: RouteContext<"/api/datasets/[id]/forecast">,
    ) => {
        const user = await requireApiUser();
        rateLimit(`forecast:${user.id}`, { limit: 30, windowMs: 10 * 60_000 });
        const { id } = await params;
        return NextResponse.json<DatasetForecastView>(
            await datasetForecast(user.id, id),
            {
                headers: { "Cache-Control": "no-store" },
            },
        );
    },
);
