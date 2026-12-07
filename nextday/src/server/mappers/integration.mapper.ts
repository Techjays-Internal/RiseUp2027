import "server-only";
import type { IntegrationDoc } from "@server/models/integration.model";
import type { InstagramStatus } from "@/lib/api-types";

export function toInstagramStatus(
    doc: IntegrationDoc | null,
    available: boolean,
): InstagramStatus {
    if (!doc || doc.status === "disconnected")
        return { available, state: "not_connected" };
    return {
        available,
        state: doc.status,
        accountName: doc.accountName,
        connectedAt: doc.connectedAt
            ? new Date(doc.connectedAt).toISOString()
            : undefined,
        error: doc.status === "failed" ? doc.lastError : undefined,
    };
}
