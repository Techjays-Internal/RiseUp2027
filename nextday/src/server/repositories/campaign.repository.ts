import "server-only";
import { connectDb } from "@server/db/connection";
import {
    Campaign,
    type CampaignDoc,
    type CampaignStatus,
    type PublishMode,
} from "@server/models/campaign.model";
import { isObjectId, toObjectId } from "@server/utils/object-id";

export const campaignRepository = {
    async create(
        userId: string,
        input: {
            chatSessionId?: string;
            title: string;
            brief: string;
            publishMode: PublishMode;
        },
    ) {
        await connectDb();
        const doc = await Campaign.create({
            ...input,
            userId: toObjectId(userId),
            chatSessionId:
                input.chatSessionId && isObjectId(input.chatSessionId)
                    ? toObjectId(input.chatSessionId)
                    : undefined,
        });
        return doc.toObject() as CampaignDoc;
    },

    async findForUser(campaignId: string, userId: string) {
        if (!isObjectId(campaignId)) return null;
        await connectDb();
        return Campaign.findOne({
            _id: campaignId,
            userId: toObjectId(userId),
        }).lean<CampaignDoc>();
    },

    async listByUser(userId: string, limit = 30) {
        await connectDb();
        return Campaign.find({ userId: toObjectId(userId) })
            .sort({ updatedAt: -1 })
            .limit(limit)
            .lean<CampaignDoc[]>();
    },

    async update(
        campaignId: string,
        fields: Partial<
            Pick<
                CampaignDoc,
                | "status"
                | "questions"
                | "summary"
                | "publishMode"
                | "brief"
                | "permalink"
            >
        >,
    ) {
        if (!isObjectId(campaignId)) return null;
        await connectDb();
        const unset =
            fields.questions === undefined && "questions" in fields
                ? { questions: 1 }
                : undefined;
        const { questions, ...rest } = fields;
        return Campaign.findOneAndUpdate(
            { _id: campaignId },
            {
                $set: { ...rest, ...(questions ? { questions } : {}) },
                ...(unset ? { $unset: unset } : {}),
            },
            { returnDocument: "after" },
        ).lean<CampaignDoc>();
    },

    async addPost(campaignId: string, postId: string) {
        await connectDb();
        await Campaign.updateOne(
            { _id: campaignId },
            { $addToSet: { postIds: toObjectId(postId) } },
        );
    },

    async bumpEventCount(campaignId: string, seq: number) {
        await connectDb();
        await Campaign.updateOne(
            { _id: campaignId },
            { $max: { eventCount: seq } },
        );
    },

    async setStatusIf(
        campaignId: string,
        from: CampaignStatus[],
        status: CampaignStatus,
    ) {
        await connectDb();
        return Campaign.findOneAndUpdate(
            { _id: campaignId, status: { $in: from } },
            { $set: { status } },
            { returnDocument: "after" },
        ).lean<CampaignDoc>();
    },
};
