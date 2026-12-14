import "server-only";
import type { ActivityRecorder } from "@agents/shared/activity";
import type { RunTrace } from "@agents/shared/run-trace";
import type { PublishMode } from "@server/models/campaign.model";
import type { MarketingPorts } from "./ports";

export interface PostCopy {
    caption: string;
    hashtags: string[];
    altText: string;
}

export interface PostReview {
    approved: boolean;
    summary: string;
    issues: string[];
}

export type CampaignOutcome = "awaiting_approval" | "published" | "failed";

export interface WorkspaceInit {
    userId: string;
    chatSessionId?: string;
    campaignId: string;
    publishMode: PublishMode;
    businessContext: string;
    recorder: ActivityRecorder;
    approvedPostId?: string;
    igUserId?: string;
    ports: MarketingPorts;
    trace?: RunTrace;
}

export class MarketingWorkspace {
    copy?: PostCopy;
    svg?: string;
    review?: PostReview;
    approvedPostId?: string;
    outcome?: CampaignOutcome;
    permalink?: string;
    readonly postIds = new Set<string>();
    publishing = false;
    private readonly controller = new AbortController();
    readonly userId: string;
    readonly chatSessionId?: string;
    readonly campaignId: string;
    readonly publishMode: PublishMode;
    readonly businessContext: string;
    readonly recorder: ActivityRecorder;
    readonly igUserId?: string;
    readonly ports: MarketingPorts;
    readonly trace?: RunTrace;

    constructor(init: WorkspaceInit) {
        this.userId = init.userId;
        this.chatSessionId = init.chatSessionId;
        this.campaignId = init.campaignId;
        this.publishMode = init.publishMode;
        this.businessContext = init.businessContext;
        this.recorder = init.recorder;
        this.approvedPostId = init.approvedPostId;
        this.igUserId = init.igUserId;
        this.ports = init.ports;
        this.trace = init.trace;
    }

    get signal() {
        return this.controller.signal;
    }

    get stopped() {
        return this.controller.signal.aborted;
    }

    stop() {
        if (this.stopped) return;
        this.recorder.record({
            kind: "status",
            agent: "marketing",
            depth: 0,
            summary: "Stop requested by the owner",
        });
        this.controller.abort();
    }

    activity(parent: string, depth: number) {
        return { recorder: this.recorder, parent, depth };
    }

    clearReview() {
        this.review = undefined;
    }

    draftSummary() {
        return {
            copy: this.copy ?? null,
            svg: this.svg ?? null,
            review: this.review ?? null,
        };
    }
}
