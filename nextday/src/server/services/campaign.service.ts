import "server-only";
import { HttpError } from "@server/http/errors";
import {
    toCampaignEvent,
    toCampaignSummary,
} from "@server/mappers/campaign.mapper";
import { toPostView } from "@server/mappers/marketing.mapper";
import { campaignRepository as campaigns } from "@server/repositories/campaign.repository";
import { campaignEventRepository as events } from "@server/repositories/campaign-event.repository";
import { marketingPostRepository as posts } from "@server/repositories/marketing-post.repository";
import type { CampaignDetail, CampaignSummary } from "@/lib/api-types";

export const campaignNotFound = () =>
    new HttpError(404, "not_found", "This campaign doesn't exist.");

export async function listCampaigns(
    userId: string,
): Promise<CampaignSummary[]> {
    return (await campaigns.listByUser(userId)).map(toCampaignSummary);
}

export async function getCampaign(
    userId: string,
    campaignId: string,
): Promise<CampaignDetail> {
    const campaign = await campaigns.findForUser(campaignId, userId);
    if (!campaign) throw campaignNotFound();
    const [eventDocs, postDocs] = await Promise.all([
        events.listForCampaign(campaignId, userId),
        posts.findManyForUser(campaign.postIds.map(String), userId),
    ]);
    return {
        ...toCampaignSummary(campaign),
        brief: campaign.brief,
        events: eventDocs.map(toCampaignEvent),
        posts: postDocs
            .sort(
                (a, b) =>
                    new Date(b.createdAt).getTime() -
                    new Date(a.createdAt).getTime(),
            )
            .map(toPostView),
    };
}
