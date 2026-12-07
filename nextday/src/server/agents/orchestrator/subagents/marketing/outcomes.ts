import "server-only";
import { ROUTES } from "@/lib/routes";
import type { MarketingWorkspace } from "./workspace";

export const campaignHref = (campaignId: string) =>
    `${ROUTES.marketing}?campaign=${campaignId}`;

export type PublishResult =
    | { published: true; mediaId?: string; permalink?: string }
    | { published: false; error: string };

export async function finishPublish(
    workspace: MarketingWorkspace,
    postId: string,
    result: PublishResult,
) {
    const updated = await workspace.ports.transitionPost(
        postId,
        workspace.userId,
        ["approved", "publishing"],
        result.published
            ? {
                  status: "published",
                  publishedAt: new Date(),
                  igMediaId: result.mediaId,
                  permalink: result.permalink,
              }
            : { status: "failed", error: result.error },
    );
    if (!updated) return null;
    workspace.postIds.add(postId);
    workspace.outcome = result.published ? "published" : "failed";
    if (result.published) workspace.permalink = result.permalink;
    await workspace.ports.notify(
        workspace.userId,
        result.published
            ? {
                  tone: "success",
                  title: "Posted to Instagram",
                  body: "Your post is live.",
                  href: result.permalink ?? campaignHref(workspace.campaignId),
              }
            : {
                  tone: "warning",
                  title: "Instagram post not published",
                  body: result.error,
                  href: campaignHref(workspace.campaignId),
              },
    );
    return updated;
}
