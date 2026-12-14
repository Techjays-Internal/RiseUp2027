import "server-only";
import { connectDb } from "@server/db/connection";
import {
    MarketingPost,
    type MarketingPostDoc,
} from "@server/models/marketing-post.model";
import { isObjectId, toObjectId } from "@server/utils/object-id";

export interface NewPost {
    chatSessionId?: string;
    campaignId?: string;
    brief: string;
    caption: string;
    hashtags: string[];
    altText?: string;
    svg?: string;
    review?: MarketingPostDoc["review"];
}

export const marketingPostRepository = {
    async create(userId: string, post: NewPost) {
        await connectDb();
        const doc = await MarketingPost.create({
            ...post,
            userId: toObjectId(userId),
            chatSessionId:
                post.chatSessionId && isObjectId(post.chatSessionId)
                    ? toObjectId(post.chatSessionId)
                    : undefined,
            campaignId:
                post.campaignId && isObjectId(post.campaignId)
                    ? toObjectId(post.campaignId)
                    : undefined,
        });
        return doc.toObject() as MarketingPostDoc;
    },

    async findForUser(postId: string, userId: string) {
        if (!isObjectId(postId)) return null;
        await connectDb();
        return MarketingPost.findOne({
            _id: postId,
            userId: toObjectId(userId),
        }).lean<MarketingPostDoc>();
    },

    async findManyForUser(postIds: string[], userId: string) {
        const ids = postIds.filter(isObjectId);
        if (!ids.length) return [];
        await connectDb();
        return MarketingPost.find({
            _id: { $in: ids },
            userId: toObjectId(userId),
        }).lean<MarketingPostDoc[]>();
    },

    async listByUser(userId: string, limit = 24) {
        await connectDb();
        return MarketingPost.find({ userId: toObjectId(userId) })
            .sort({ createdAt: -1 })
            .limit(limit)
            .lean<MarketingPostDoc[]>();
    },

    async update(
        postId: string,
        userId: string,
        fields: Partial<Omit<MarketingPostDoc, "_id" | "userId">>,
    ) {
        if (!isObjectId(postId)) return null;
        await connectDb();
        return MarketingPost.findOneAndUpdate(
            { _id: postId, userId: toObjectId(userId) },
            { $set: fields },
            { returnDocument: "after" },
        ).lean<MarketingPostDoc>();
    },

    async transition(
        postId: string,
        userId: string,
        from: MarketingPostDoc["status"][],
        fields: Partial<MarketingPostDoc>,
    ) {
        if (!isObjectId(postId)) return null;
        await connectDb();
        return MarketingPost.findOneAndUpdate(
            { _id: postId, userId: toObjectId(userId), status: { $in: from } },
            { $set: fields },
            { returnDocument: "after" },
        ).lean<MarketingPostDoc>();
    },
};
