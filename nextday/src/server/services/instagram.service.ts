import "server-only";
import { env } from "@server/config/env";
import { HttpError } from "@server/http/errors";
import {
    composioConfigured,
    isNotFound,
} from "@server/integrations/composio/client";
import {
    createConnectLink,
    createInstagramSession,
    deleteConnectedAccount,
    executeInSession,
    instagramConnection,
} from "@server/integrations/composio/sessions";
import { toInstagramStatus } from "@server/mappers/integration.mapper";
import { integrationRepository as integrations } from "@server/repositories/integration.repository";
import type { InstagramStatus } from "@/lib/api-types";

export const INSTAGRAM_CALLBACK_PATH = "/api/integrations/instagram/callback";
const NOT_FINISHED = "Instagram didn't finish connecting. Please try again.";

const unavailable = () =>
    new HttpError(
        503,
        "service_unavailable",
        "Instagram connections aren't available right now. Please try again later.",
    );

export async function getInstagramStatus(
    userId: string,
): Promise<InstagramStatus> {
    return toInstagramStatus(
        await integrations.find(userId, "instagram"),
        composioConfigured(),
    );
}

export async function isInstagramConnected(userId: string) {
    return (
        (await integrations.find(userId, "instagram"))?.status === "connected"
    );
}

export async function instagramAccount(userId: string) {
    return integrations.find(userId, "instagram");
}

export async function instagramSession(userId: string) {
    return (
        (await integrations.find(userId, "instagram"))?.composioSessionId ??
        null
    );
}

export async function startInstagramConnect(userId: string) {
    if (!composioConfigured()) throw unavailable();
    try {
        const current = await integrations.find(userId, "instagram");
        const sessionId =
            current?.composioSessionId ??
            (await createInstagramSession(userId));
        const callback = new URL(
            INSTAGRAM_CALLBACK_PATH,
            env().APP_URL,
        ).toString();
        const link = await createConnectLink(sessionId, callback);
        await integrations.upsert(userId, "instagram", {
            status: current?.status === "connected" ? "connected" : "pending",
            composioSessionId: sessionId,
            lastError: undefined,
        });
        return { redirectUrl: link.redirectUrl };
    } catch (error) {
        console.error(
            "[instagram] connect link failed:",
            (error as Error).message,
        );
        throw unavailable();
    }
}

async function instagramProfile(sessionId: string) {
    try {
        const result = await executeInSession(
            sessionId,
            "INSTAGRAM_GET_USER_INFO",
            {},
        );
        const data = ((result.data as { data?: unknown }).data ??
            result.data) as {
            id?: string;
            username?: string;
            name?: string;
        };
        return { accountId: data.id, accountName: data.username ?? data.name };
    } catch (error) {
        console.warn(
            "[instagram] couldn't read the account profile:",
            (error as Error).message,
        );
        return {};
    }
}

export async function completeInstagramConnect(
    userId: string,
    {
        status,
        connectedAccountId,
    }: { status: string | null; connectedAccountId: string | null },
) {
    const fail = async (reason: string) => {
        await integrations.upsert(userId, "instagram", {
            status: "failed",
            lastError: reason,
        });
        return false;
    };
    const sessionId = await instagramSession(userId);
    if (status !== "success" || !sessionId) return fail(NOT_FINISHED);
    try {
        const account = await instagramConnection(sessionId);
        if (!account?.active) return fail(NOT_FINISHED);
        if (
            connectedAccountId &&
            account.connectedAccountId &&
            account.connectedAccountId !== connectedAccountId
        ) {
            return fail(NOT_FINISHED);
        }
        const profile = await instagramProfile(sessionId);
        await integrations.upsert(userId, "instagram", {
            status: "connected",
            connectedAccountId:
                account.connectedAccountId ?? connectedAccountId ?? undefined,
            accountId: profile.accountId,
            accountName: profile.accountName,
            connectedAt: new Date(),
            lastError: undefined,
        });
        return true;
    } catch (error) {
        console.error(
            "[instagram] verifying the connection failed:",
            (error as Error).message,
        );
        return fail(
            "We couldn't verify the Instagram connection. Please try again.",
        );
    }
}

export async function disconnectInstagram(userId: string) {
    const current = await integrations.find(userId, "instagram");
    if (current?.connectedAccountId && composioConfigured()) {
        try {
            await deleteConnectedAccount(current.connectedAccountId);
        } catch (error) {
            if (!isNotFound(error)) {
                console.error(
                    "[instagram] disconnect failed:",
                    (error as Error).message,
                );
                throw unavailable();
            }
        }
    }
    await integrations.markDisconnected(userId, "instagram");
}
