import "server-only";
import { connectDb } from "@server/db/connection";
import {
    Integration,
    type IntegrationDoc,
    type IntegrationProvider,
    type IntegrationStatus,
} from "@server/models/integration.model";
import { toObjectId } from "@server/utils/object-id";

type IntegrationUpdate = Partial<
    Pick<
        IntegrationDoc,
        | "composioSessionId"
        | "connectedAccountId"
        | "accountId"
        | "accountName"
        | "connectedAt"
        | "lastError"
    >
> & { status?: IntegrationStatus };

export const integrationRepository = {
    async find(userId: string, provider: IntegrationProvider) {
        await connectDb();
        return Integration.findOne({
            userId: toObjectId(userId),
            provider,
        }).lean<IntegrationDoc>();
    },

    async upsert(
        userId: string,
        provider: IntegrationProvider,
        update: IntegrationUpdate,
    ) {
        await connectDb();
        const uid = toObjectId(userId);
        return Integration.findOneAndUpdate(
            { userId: uid, provider },
            { $set: update, $setOnInsert: { userId: uid, provider } },
            { upsert: true, returnDocument: "after" },
        ).lean<IntegrationDoc>();
    },

    async markDisconnected(userId: string, provider: IntegrationProvider) {
        await connectDb();
        await Integration.updateOne(
            { userId: toObjectId(userId), provider },
            {
                $set: { status: "disconnected" },
                $unset: {
                    connectedAccountId: 1,
                    accountId: 1,
                    accountName: 1,
                    connectedAt: 1,
                    lastError: 1,
                },
            },
        );
    },
};
