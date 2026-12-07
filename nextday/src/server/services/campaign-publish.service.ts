import "server-only";
import { activeRun } from "@marketing/active-runs";
import { launchMarketingTask } from "@marketing/run";
import { HttpError } from "@server/http/errors";
import { toCampaignSummary } from "@server/mappers/campaign.mapper";
import { toPostView } from "@server/mappers/marketing.mapper";
import { publishLive } from "@server/realtime/bus";
import { campaignRepository as campaigns } from "@server/repositories/campaign.repository";
import { campaignNotFound } from "./campaign.service";
import { isInstagramConnected } from "./instagram.service";
import { approvePost } from "./marketing.service";

const busy = () =>
    new HttpError(
        409,
        "conflict",
        "This campaign is still working. Please wait for it to finish.",
    );

async function launchOrThrow(task: Parameters<typeof launchMarketingTask>[0]) {
    const launched = await launchMarketingTask(task);
    if (!launched.ok)
        throw launched.reason === "busy" ? busy() : campaignNotFound();
    return launched.campaign;
}

export async function approveCampaignPost(
    userId: string,
    campaignId: string,
    postId: string,
) {
    const campaign = await campaigns.findForUser(campaignId, userId);
    if (!campaign) throw campaignNotFound();
    if (!campaign.postIds.some((id) => String(id) === postId)) {
        throw new HttpError(
            404,
            "not_found",
            "This post isn't part of the campaign.",
        );
    }
    if (campaign.status === "publishing" || campaign.status === "running")
        throw busy();
    if (!(await isInstagramConnected(userId))) {
        throw new HttpError(
            409,
            "conflict",
            "Connect Instagram before publishing.",
        );
    }

    const post = await approvePost(userId, postId);
    if (post)
        publishLive(userId, { type: "post_updated", post: toPostView(post) });

    return launchOrThrow({
        userId,
        campaignId,
        approvedPostId: postId,
        request: `The owner approved post ${postId} on the Marketing page. Publish it to Instagram now, exactly as saved, and report the result.`,
    });
}

export async function stopCampaign(userId: string, campaignId: string) {
    const campaign = await campaigns.findForUser(campaignId, userId);
    if (!campaign) throw campaignNotFound();
    if (campaign.status !== "running" && campaign.status !== "publishing") {
        throw new HttpError(409, "conflict", "This campaign isn't running.");
    }
    const run = activeRun(campaignId);
    if (run?.publishing) {
        throw new HttpError(
            409,
            "conflict",
            "It's already posting to Instagram, so it can't be stopped now. It will finish in a moment.",
        );
    }
    if (run) {
        run.stop();
        return toCampaignSummary(campaign);
    }
    const updated = await campaigns.update(campaignId, { status: "stopped" });
    if (!updated) throw campaignNotFound();
    const summary = toCampaignSummary(updated);
    publishLive(userId, { type: "campaign_updated", campaign: summary });
    return summary;
}
