import { handle } from "@server/http/handler";
import { requireApiUser } from "@server/services/auth.service";
import { markNotificationsRead } from "@server/services/notification.service";

export const POST = handle(async () => {
    const user = await requireApiUser();
    await markNotificationsRead(user.id);
    return new Response(null, { status: 204 });
});
