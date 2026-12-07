import "server-only";
import type {
    MarketingPostDoc,
    PostStatus,
} from "@server/models/marketing-post.model";
import type { NotificationTone } from "@server/models/notification.model";
import type { NewPost } from "@server/repositories/marketing-post.repository";
import type { MarketingWorkspace } from "./workspace";

export interface StoredPost {
    id: string;
    status: PostStatus;
    caption: string;
    hashtags: string[];
    altText?: string;
    svg?: string;
}

export type PostUpdate = Partial<
    Pick<
        MarketingPostDoc,
        | "status"
        | "approvedAt"
        | "approvedBy"
        | "publishedAt"
        | "igMediaId"
        | "permalink"
        | "error"
    >
>;

export interface OwnerNotice {
    tone: NotificationTone;
    title: string;
    body?: string;
    href?: string;
}

export interface MarketingPorts {
    findPost(postId: string, userId: string): Promise<StoredPost | null>;
    createPost(userId: string, post: NewPost): Promise<string>;
    transitionPost(
        postId: string,
        userId: string,
        from: PostStatus[],
        fields: PostUpdate,
    ): Promise<StoredPost | null>;
    notify(userId: string, notice: OwnerNotice): Promise<void>;
    publish(workspace: MarketingWorkspace, request: string): Promise<unknown>;
}
