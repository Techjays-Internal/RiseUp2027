import "server-only";
import type { Composio } from "@composio/core";
import { env } from "@server/config/env";

let client: Promise<Composio> | null = null;

export function composioConfigured() {
    return Boolean(env().COMPOSIO_API_KEY);
}

export function composio() {
    const apiKey = env().COMPOSIO_API_KEY;
    if (!apiKey) throw new Error("COMPOSIO_API_KEY is not set");
    client ??= import("@composio/core").then(
        ({ Composio }) => new Composio({ apiKey }),
    );
    return client;
}

export function isNotFound(error: unknown) {
    return (error as { statusCode?: number } | null)?.statusCode === 404;
}
