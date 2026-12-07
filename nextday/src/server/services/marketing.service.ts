import "server-only";
import { HttpError } from "@server/http/errors";
import { toPostMap } from "@server/mappers/marketing.mapper";
import { marketingPostRepository as posts } from "@server/repositories/marketing-post.repository";

export async function postsByIds(userId: string, ids: string[]) {
    return ids.length
        ? toPostMap(await posts.findManyForUser(ids, userId))
        : {};
}

export async function approvePost(userId: string, postId: string) {
    const post = await posts.findForUser(postId, userId);
    if (!post)
        throw new HttpError(404, "not_found", "This post doesn't exist.");
    if (post.status === "approved") return post;
    if (post.status !== "draft" && post.status !== "failed") {
        throw new HttpError(
            409,
            "conflict",
            "This post has already been published.",
        );
    }
    if (!post.review?.approved) {
        throw new HttpError(
            409,
            "conflict",
            "This draft didn't pass review yet. Ask for a revised version in chat first.",
        );
    }
    return posts.transition(postId, userId, ["draft", "failed"], {
        status: "approved",
        approvedAt: new Date(),
        approvedBy: "owner",
        error: undefined,
    });
}
