import "server-only";
import { connectDb } from "@server/db/connection";
import {
    CampaignEvent,
    type CampaignEventDoc,
} from "@server/models/campaign-event.model";
import { toObjectId } from "@server/utils/object-id";

export type NewCampaignEvent = Omit<
    CampaignEventDoc,
    "_id" | "campaignId" | "userId"
>;

export const campaignEventRepository = {
    async create(campaignId: string, userId: string, event: NewCampaignEvent) {
        await connectDb();
        const doc = await CampaignEvent.create({
            ...event,
            campaignId: toObjectId(campaignId),
            userId: toObjectId(userId),
        });
        return doc.toObject() as CampaignEventDoc;
    },

    async listForCampaign(campaignId: string, userId: string) {
        await connectDb();
        return CampaignEvent.find({
            campaignId: toObjectId(campaignId),
            userId: toObjectId(userId),
        })
            .sort({ seq: 1 })
            .lean<CampaignEventDoc[]>();
    },
};
