import "server-only";
import { ActivityRecorder } from "@agents/shared/activity";
import { businessContext } from "@agents/shared/business-context";
import { runSubagent } from "@agents/shared/delegate";
import {
    RUN_LIMITS,
    RunBudget,
    withRunBudget,
} from "@agents/shared/guardrails/run-limits";
import { defaultStores } from "@agents/shared/stores";
import { buildMarketingAgent, MARKETING } from "@marketing/agent";
import { campaignHref, finishPublish } from "@marketing/outcomes";
import { MarketingWorkspace } from "@marketing/workspace";
import { toCampaignSummary } from "@server/mappers/campaign.mapper";
import { toPostView } from "@server/mappers/marketing.mapper";
import type {
    CampaignDoc,
    CampaignStatus,
    PublishMode,
} from "@server/models/campaign.model";
import { publishLive } from "@server/realtime/bus";
import { campaignRepository as campaigns } from "@server/repositories/campaign.repository";
import { marketingPostRepository as posts } from "@server/repositories/marketing-post.repository";
import { instagramAccount } from "@server/services/instagram.service";
import { mongoMarketingPorts } from "@server/services/marketing-ports.service";
import { notify } from "@server/services/notification.service";
import { runInBackground } from "@server/utils/background";
import type { CampaignSummary } from "@/lib/api-types";
import { trackRun } from "./active-runs";

const TITLE_MAX = 70;

function titleFrom(request: string) {
    const text =
        request
            .replace(/^goal:\s*/i, "")
            .split(/[.\n]/)[0]
            ?.trim() || "Instagram campaign";
    return text.length > TITLE_MAX ? `${text.slice(0, TITLE_MAX - 1)}…` : text;
}

async function saveCampaign(
    campaignId: string,
    fields: Parameters<typeof campaigns.update>[1],
) {
    const updated = await campaigns.update(campaignId, fields);
    if (updated)
        publishLive(String(updated.userId), {
            type: "campaign_updated",
            campaign: toCampaignSummary(updated),
        });
    return updated;
}

export interface MarketingTask {
    userId: string;
    request: string;
    chatSessionId?: string;
    campaignId?: string;
    publishMode?: PublishMode;
    approvedPostId?: string;
}

export interface MarketingTaskResult {
    campaign_id: string;
    status: CampaignStatus;
    publish_mode: PublishMode;
    report: string;
    post_ids: string[];
}

export async function startCampaign(
    userId: string,
    input: {
        request: string;
        chatSessionId?: string;
        publishMode: PublishMode;
    },
) {
    const campaign = await campaigns.create(userId, {
        chatSessionId: input.chatSessionId,
        title: titleFrom(input.request),
        brief: input.request,
        publishMode: input.publishMode,
    });
    publishLive(userId, {
        type: "campaign_updated",
        campaign: toCampaignSummary(campaign),
    });
    return campaign;
}

export async function runMarketingTask(
    task: MarketingTask,
): Promise<MarketingTaskResult> {
    const existing: CampaignDoc | null = task.campaignId
        ? await campaigns.findForUser(task.campaignId, task.userId)
        : null;
    if (task.campaignId && !existing) throw new Error("Campaign not found");
    const campaign =
        existing ??
        (await startCampaign(task.userId, {
            request: task.request,
            chatSessionId: task.chatSessionId,
            publishMode: task.publishMode ?? "approval",
        }));
    const campaignId = String(campaign._id);
    const publishMode = task.publishMode ?? campaign.publishMode;

    await saveCampaign(campaignId, {
        status: task.approvedPostId ? "publishing" : "running",
        questions: undefined,
        publishMode,
    });

    const [context, instagram] = await Promise.all([
        businessContext(defaultStores, task.userId),
        instagramAccount(task.userId),
    ]);
    const recorder = new ActivityRecorder(
        task.userId,
        campaignId,
        task.chatSessionId ??
            (campaign.chatSessionId
                ? String(campaign.chatSessionId)
                : undefined),
        campaign.eventCount ?? 0,
    );
    const workspace = new MarketingWorkspace({
        userId: task.userId,
        chatSessionId: recorder.chatSessionId,
        campaignId,
        publishMode,
        businessContext: context,
        recorder,
        approvedPostId: task.approvedPostId,
        igUserId: instagram?.accountId,
        ports: mongoMarketingPorts,
    });

    recorder.record({
        kind: "status",
        agent: MARKETING,
        depth: 0,
        summary: task.approvedPostId
            ? "Owner approved the post. Publishing started."
            : existing
              ? "Campaign resumed with new instructions"
              : `Campaign started (${publishMode === "auto" ? "auto-post" : "approval before posting"})`,
        detail: task.request,
    });

    let report = "";
    let status: CampaignStatus;
    const untrack = trackRun(workspace);
    try {
        report = (
            await runSubagent(
                buildMarketingAgent(workspace),
                task.request,
                workspace.signal,
            )
        ).report;
        status = workspace.outcome ?? "failed";
    } catch (error) {
        if (!workspace.stopped)
            console.error("[marketing] campaign run failed:", error);
        report = "The marketing team couldn't finish this task.";
        status = "failed";
    } finally {
        untrack();
    }
    if (workspace.stopped && workspace.outcome !== "published") {
        status = "stopped";
        report = "Stopped by the owner.";
    }

    if (task.approvedPostId && !workspace.outcome && status !== "stopped") {
        await finishPublish(workspace, task.approvedPostId, {
            published: false,
            error: "Publishing didn't complete. You can approve it again to retry.",
        });
        status = "failed";
    }

    if (status === "stopped" && task.approvedPostId) {
        const reverted = await posts.transition(
            task.approvedPostId,
            task.userId,
            ["approved"],
            { status: "draft" },
        );
        if (reverted)
            publishLive(task.userId, {
                type: "post_updated",
                post: toPostView(reverted),
            });
    }

    if (status === "failed" && workspace.outcome !== "failed") {
        await notify(task.userId, {
            tone: "warning",
            title: "Campaign couldn't finish",
            body: "Nothing was posted. Open the campaign to see what happened.",
            href: campaignHref(campaignId),
        });
    }

    recorder.record({
        kind: "status",
        agent: MARKETING,
        depth: 0,
        summary: STATUS_SUMMARY[status],
        ok: status !== "failed" && status !== "stopped",
    });
    await recorder.flush();
    await saveCampaign(campaignId, {
        status,
        summary: report.slice(0, 1500),
        ...(workspace.permalink ? { permalink: workspace.permalink } : {}),
    });

    return {
        campaign_id: campaignId,
        status,
        publish_mode: publishMode,
        report,
        post_ids: [...workspace.postIds],
    };
}

const STATUS_SUMMARY: Record<CampaignStatus, string> = {
    running: "Campaign running",
    needs_input: "Waiting for details from the owner",
    awaiting_approval: "Draft ready: waiting for the owner's approval",
    publishing: "Publishing",
    published: "Published to Instagram",
    failed: "Campaign stopped: nothing was posted",
    stopped: "Stopped by the owner",
    completed: "Campaign step finished",
};

export type LaunchResult =
    | { ok: true; campaign: CampaignSummary }
    | { ok: false; reason: "not_found" | "busy" };

export async function launchMarketingTask(
    task: MarketingTask,
): Promise<LaunchResult> {
    const existing = task.campaignId
        ? await campaigns.findForUser(task.campaignId, task.userId)
        : null;
    if (task.campaignId && !existing) return { ok: false, reason: "not_found" };
    if (
        existing &&
        (existing.status === "running" || existing.status === "publishing")
    ) {
        return { ok: false, reason: "busy" };
    }
    const campaign =
        existing ??
        (await startCampaign(task.userId, {
            request: task.request,
            chatSessionId: task.chatSessionId,
            publishMode: task.publishMode ?? "approval",
        }));
    const campaignId = String(campaign._id);
    const running = await saveCampaign(campaignId, {
        status: task.approvedPostId ? "publishing" : "running",
        questions: undefined,
    });
    runInBackground("marketing", () =>
        withRunBudget(new RunBudget(RUN_LIMITS.marketing), () =>
            runMarketingTask({ ...task, campaignId }),
        ),
    );
    return { ok: true, campaign: toCampaignSummary(running ?? campaign) };
}
