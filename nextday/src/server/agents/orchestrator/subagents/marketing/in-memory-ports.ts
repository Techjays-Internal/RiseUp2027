import "server-only";
import type { NewPost } from "@server/repositories/marketing-post.repository";
import { finishPublish } from "./outcomes";
import type {
    MarketingPorts,
    OwnerNotice,
    PostUpdate,
    StoredPost,
} from "./ports";
import type { MarketingWorkspace } from "./workspace";

export type MemoryPost = StoredPost & NewPost & PostUpdate;

export class InMemoryMarketingPorts implements MarketingPorts {
    readonly posts = new Map<string, MemoryPost>();
    readonly notices: OwnerNotice[] = [];
    readonly publishCalls: { postId?: string; request: string }[] = [];
    private counter = 0;

    constructor(private readonly publishSucceeds = true) {}

    seedPost(post: Omit<MemoryPost, "id">) {
        const id = `post_${++this.counter}`;
        this.posts.set(id, { ...post, id });
        return id;
    }

    async findPost(postId: string) {
        return this.posts.get(postId) ?? null;
    }

    async createPost(_userId: string, post: NewPost) {
        return this.seedPost({ ...post, status: "draft" });
    }

    async transitionPost(
        postId: string,
        _userId: string,
        from: StoredPost["status"][],
        fields: PostUpdate,
    ) {
        const post = this.posts.get(postId);
        if (!post || !from.includes(post.status)) return null;
        Object.assign(post, fields);
        return post;
    }

    async notify(_userId: string, notice: OwnerNotice) {
        this.notices.push(notice);
    }

    async publish(workspace: MarketingWorkspace, request: string) {
        const postId = workspace.approvedPostId;
        this.publishCalls.push({ postId, request });
        if (!postId) return { published: false, error: "No approved post." };
        await finishPublish(
            workspace,
            postId,
            this.publishSucceeds
                ? { published: true, mediaId: "stubbed-publish" }
                : { published: false, error: "Instagram rejected the post." },
        );
        return { published: this.publishSucceeds };
    }
}
