import { handle } from "@server/http/handler";
import { requireApiUser } from "@server/services/auth.service";
import { forecastAccuracy } from "@server/services/forecast-feedback.service";
import { NextResponse } from "next/server";

export const GET = handle(async () => {
    const user = await requireApiUser();
    return NextResponse.json(await forecastAccuracy(user.id), {
        headers: { "Cache-Control": "no-store" },
    });
});
