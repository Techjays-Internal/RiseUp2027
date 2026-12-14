import { handle } from "@server/http/handler";
import { clearSessionCookie } from "@server/security/session";

export const POST = handle(async () => {
    await clearSessionCookie();
    return new Response(null, { status: 204 });
});
