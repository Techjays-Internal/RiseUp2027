import type { ProcurementEventView } from "./procurement";
export type ApiErrorCode =
    | "validation_error"
    | "invalid_credentials"
    | "email_taken"
    | "unauthenticated"
    | "rate_limited"
    | "service_unavailable"
    | "not_found"
    | "conflict"
    | "internal_error";

export interface ApiError {
    error: {
        code: ApiErrorCode;
        message: string;
        fields?: Record<string, string>;
    };
}

export interface AuthUser {
    id: string;
    email: string;
    createdAt: string;
}

export interface AuthResponse {
    user: AuthUser;
}

export interface ChatMessage {
    role: "user" | "assistant";
    content: string;
    at: string;
    toolsUsed?: string[];
    postIds?: string[];
    campaignIds?: string[];
    procurementRunIds?: string[];
    datasetIds?: string[];
    chartIds?: string[];
    code?: string[];
    guardrails?: string[];
    feedback?: { rating: "up" | "down"; note?: string };
}

export interface BusinessProfileView {
    owner_name?: string;
    business_name?: string;
    business_type?: string;
    city?: string;
    opening_hours?: string;
    preferred_language?: string;
    items?: { name: string; unit?: string; perishable?: boolean }[];
    notes?: string;
    onboardingComplete: boolean;
}

export interface OnboardingSessionView {
    id: string;
    complete: boolean;
    messages: ChatMessage[];
}

export interface OnboardingState {
    session: OnboardingSessionView;
    profile: BusinessProfileView | null;
}

export interface OnboardingTurnResponse {
    reply: ChatMessage;
    complete: boolean;
    profile: BusinessProfileView | null;
}

export interface ChatSummary {
    id: string;
    title: string;
    createdAt: string;
    updatedAt: string;
    messageCount: number;
}

export interface ChatDetail {
    id: string;
    title: string;
    messages: ChatMessage[];
    posts: Record<string, MarketingPostView>;
    datasetIds: string[];
    createdAt: string;
    updatedAt: string;
}

export interface ChatListResponse {
    sessions: ChatSummary[];
}

export interface ChatTurnResponse {
    reply: ChatMessage;
    posts: Record<string, MarketingPostView>;
    title: string;
    updatedAt: string;
}

export type IntegrationState =
    | "not_connected"
    | "pending"
    | "connected"
    | "failed";

export interface InstagramStatus {
    available: boolean;
    state: IntegrationState;
    accountName?: string;
    connectedAt?: string;
    error?: string;
}

export type PostStatus =
    | "draft"
    | "approved"
    | "publishing"
    | "published"
    | "failed";

export interface MarketingPostView {
    id: string;
    campaignId?: string;
    caption: string;
    hashtags: string[];
    altText?: string;
    svg?: string;
    review?: { approved?: boolean; summary?: string; issues?: string[] };
    status: PostStatus;
    permalink?: string;
    error?: string;
    createdAt: string;
    publishedAt?: string;
}

export type CampaignStatus =
    | "running"
    | "needs_input"
    | "awaiting_approval"
    | "publishing"
    | "published"
    | "failed"
    | "completed"
    | "stopped";
export type PublishMode = "approval" | "auto";

export interface CampaignSummary {
    id: string;
    title: string;
    status: CampaignStatus;
    publishMode: PublishMode;
    chatSessionId?: string;
    postIds: string[];
    questions?: string[];
    summary?: string;
    permalink?: string;
    eventCount: number;
    createdAt: string;
    updatedAt: string;
}

export type CampaignEventKind =
    | "agent_started"
    | "agent_finished"
    | "tool_called"
    | "tool_result"
    | "message"
    | "status";

export interface CampaignEventView {
    id: string;
    seq: number;
    at: string;
    kind: CampaignEventKind;
    agent: string;
    parent?: string;
    depth: number;
    tool?: string;
    summary: string;
    detail?: string;
    ok?: boolean;
    durationMs?: number;
}

export interface CampaignDetail extends CampaignSummary {
    brief: string;
    events: CampaignEventView[];
    posts: MarketingPostView[];
}

export interface CampaignListResponse {
    campaigns: CampaignSummary[];
}

export type NotificationTone = "success" | "info" | "warning";

export interface NotificationView {
    id: string;
    tone: NotificationTone;
    title: string;
    body?: string;
    href?: string;
    read: boolean;
    createdAt: string;
}

export interface NotificationListResponse {
    notifications: NotificationView[];
    unread: number;
}

export type LiveEvent =
    | {
          type: "campaign_event";
          campaignId: string;
          chatSessionId?: string;
          event: CampaignEventView;
      }
    | { type: "campaign_updated"; campaign: CampaignSummary }
    | { type: "post_updated"; post: MarketingPostView }
    | { type: "notification"; notification: NotificationView; unread: number }
    | { type: "procurement_event"; runId: string; event: ProcurementEventView };
