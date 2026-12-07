import { SESSION_COOKIE, verifySession } from "@server/security/session";
import { type NextRequest, NextResponse } from "next/server";
import { ROUTES } from "@/lib/routes";

export async function proxy(request: NextRequest) {
    const { pathname } = request.nextUrl;
    const session = await verifySession(
        request.cookies.get(SESSION_COOKIE)?.value,
    );

    if (
        (pathname.startsWith(ROUTES.dashboard) ||
            pathname.startsWith(ROUTES.onboarding)) &&
        !session
    ) {
        return NextResponse.redirect(new URL(ROUTES.login, request.nextUrl));
    }
    if ((pathname === ROUTES.login || pathname === ROUTES.signup) && session) {
        return NextResponse.redirect(
            new URL(ROUTES.dashboard, request.nextUrl),
        );
    }
    return NextResponse.next();
}

export const config = {
    matcher: ["/dashboard/:path*", "/onboarding", "/login", "/signup"],
};
