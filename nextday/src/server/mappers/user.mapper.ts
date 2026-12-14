import "server-only";
import type { UserDoc } from "@server/models/user.model";
import type { AuthUser } from "@/lib/api-types";

export function toAuthUser(
    user: Pick<UserDoc, "_id" | "email" | "createdAt">,
): AuthUser {
    return {
        id: String(user._id),
        email: user.email,
        createdAt: (user.createdAt ?? new Date()).toISOString(),
    };
}
