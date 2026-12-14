import "server-only";
import { withRetry } from "@server/utils/retry";
import { composio } from "./client";

export const INSTAGRAM = "instagram";

export async function createInstagramSession(userId: string) {
    const session = await (await composio()).create(userId, {
        toolkits: [INSTAGRAM],
        sessionPreset: "direct_tools",
        manageConnections: false,
    });
    return session.sessionId;
}

const openSession = (sessionId: string) =>
    withRetry(async () => (await composio()).sessions.use(sessionId));

export async function sessionMcp(sessionId: string) {
    const session = await withRetry(async () =>
        (await composio()).sessions.use(sessionId, { mcp: true }),
    );
    return { url: session.mcp.url, headers: session.mcp.headers ?? {} };
}

export async function createConnectLink(
    sessionId: string,
    callbackUrl: string,
) {
    const request = await (await openSession(sessionId)).authorize(INSTAGRAM, {
        callbackUrl,
    });
    if (!request.redirectUrl)
        throw new Error("Composio did not return a connect link");
    return { redirectUrl: request.redirectUrl, connectedAccountId: request.id };
}

export async function instagramConnection(sessionId: string) {
    const session = await openSession(sessionId);
    const { items } = await withRetry(() =>
        session.toolkits({ toolkits: [INSTAGRAM] }),
    );
    const connection = items.find((t) => t.slug === INSTAGRAM)?.connection;
    if (!connection) return null;
    return {
        active:
            connection.isActive &&
            connection.connectedAccount?.status === "ACTIVE",
        connectedAccountId: connection.connectedAccount?.id,
    };
}

export async function executeInSession(
    sessionId: string,
    toolSlug: string,
    args: Record<string, unknown>,
) {
    return (await openSession(sessionId)).execute(toolSlug, args);
}

export async function deleteConnectedAccount(connectedAccountId: string) {
    await (await composio()).connectedAccounts.delete(connectedAccountId);
}

export async function uploadToolFile({
    tool,
    filename,
    mimetype,
    bytes,
}: {
    tool: string;
    filename: string;
    mimetype: string;
    bytes: Buffer;
}) {
    return withRetry(async () =>
        (await composio()).files.upload({
            file: new File([new Uint8Array(bytes)], filename, {
                type: mimetype,
            }),
            toolSlug: tool,
            toolkitSlug: INSTAGRAM,
        }),
    );
}
