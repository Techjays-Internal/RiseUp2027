import { getCurrentUser } from "@server/services/auth.service";
import { completeInstagramConnect } from "@server/services/instagram.service";
import { NextResponse } from "next/server";
import { ROUTES } from "@/lib/routes";

export async function GET(request: Request) {
    const url = new URL(request.url);
    const user = await getCurrentUser();
    if (!user) return NextResponse.redirect(new URL(ROUTES.login, url));

    const connected = await completeInstagramConnect(user.id, {
        status: url.searchParams.get("status"),
        connectedAccountId: url.searchParams.get("connected_account_id"),
    });
    const target = new URL(ROUTES.marketing, url);
    target.searchParams.set("instagram", connected ? "connected" : "failed");
    return NextResponse.redirect(target);
}
