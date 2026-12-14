import "server-only";
import { runSubagent } from "@agents/shared/delegate";
import type { MarketingPorts, StoredPost } from "@marketing/ports";
import { buildInstagramPublisher } from "@marketing/subagents/instagram-publisher/agent";
import { toPostView } from "@server/mappers/marketing.mapper";
import type { MarketingPostDoc } from "@server/models/marketing-post.model";
import { publishLive } from "@server/realtime/bus";
import { campaignRepository as campaigns } from "@server/repositories/campaign.repository";
import { marketingPostRepository as posts } from "@server/repositories/marketing-post.repository";
import { notify } from "./notification.service";

const stored = (post: MarketingPostDoc): StoredPost => ({
    id: String(post._id),
    status: post.status,
    caption: post.caption,
    hashtags: post.hashtags,
    altText: post.altText,
    svg: post.svg,
});

export const mongoMarketingPorts: MarketingPorts = {
    async findPost(postId, userId) {
        const post = await posts.findForUser(postId, userId);
        return post ? stored(post) : null;
    },

    async createPost(userId, input) {
        const post = await posts.create(userId, input);
        const postId = String(post._id);
        if (input.campaignId) await campaigns.addPost(input.campaignId, postId);
        publishLive(userId, { type: "post_updated", post: toPostView(post) });
        return postId;
    },

    async transitionPost(postId, userId, from, fields) {
        const updated = await posts.transition(postId, userId, from, fields);
        if (!updated) return null;
        publishLive(userId, {
            type: "post_updated",
            post: toPostView(updated),
        });
        return stored(updated);
    },

    notify: (userId, notice) => notify(userId, notice),

    async publish(workspace, request) {
        const { agent, close } = await buildInstagramPublisher(workspace);
        try {
            return await runSubagent(agent, request);
        } finally {
            await close().catch(() => undefined);
        }
    },
};
