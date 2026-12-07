import "server-only";
import type { MarketingPostDoc } from "@server/models/marketing-post.model";
import type { MarketingPostView } from "@/lib/api-types";

export const toPostView = (p: MarketingPostDoc): MarketingPostView => ({
    id: String(p._id),
    campaignId: p.campaignId ? String(p.campaignId) : undefined,
    caption: p.caption,
    hashtags: p.hashtags ?? [],
    altText: p.altText,
    svg: p.svg,
    review: p.review,
    status: p.status,
    permalink: p.permalink,
    error: p.error,
    createdAt: new Date(p.createdAt).toISOString(),
    publishedAt: p.publishedAt
        ? new Date(p.publishedAt).toISOString()
        : undefined,
});

export const toPostMap = (posts: MarketingPostDoc[]) =>
    Object.fromEntries(posts.map((p) => [String(p._id), toPostView(p)]));
