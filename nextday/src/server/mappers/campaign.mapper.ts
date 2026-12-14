import "server-only";
import type { CampaignDoc } from "@server/models/campaign.model";
import type { CampaignEventDoc } from "@server/models/campaign-event.model";
import type { NotificationDoc } from "@server/models/notification.model";
import type {
    CampaignEventView,
    CampaignSummary,
    NotificationView,
} from "@/lib/api-types";

export const toCampaignSummary = (c: CampaignDoc): CampaignSummary => ({
    id: String(c._id),
    title: c.title,
    status: c.status,
    publishMode: c.publishMode,
    chatSessionId: c.chatSessionId ? String(c.chatSessionId) : undefined,
    postIds: (c.postIds ?? []).map(String),
    questions: c.questions?.length ? c.questions : undefined,
    summary: c.summary,
    permalink: c.permalink,
    eventCount: c.eventCount ?? 0,
    createdAt: new Date(c.createdAt).toISOString(),
    updatedAt: new Date(c.updatedAt).toISOString(),
});

export const toCampaignEvent = (e: CampaignEventDoc): CampaignEventView => ({
    id: String(e._id),
    seq: e.seq,
    at: new Date(e.at).toISOString(),
    kind: e.kind,
    agent: e.agent,
    parent: e.parent,
    depth: e.depth ?? 0,
    tool: e.tool,
    summary: e.summary,
    detail: e.detail,
    ok: e.ok,
    durationMs: e.durationMs,
});

export const toNotification = (n: NotificationDoc): NotificationView => ({
    id: String(n._id),
    tone: n.tone,
    title: n.title,
    body: n.body,
    href: n.href,
    read: Boolean(n.readAt),
    createdAt: new Date(n.createdAt).toISOString(),
});
