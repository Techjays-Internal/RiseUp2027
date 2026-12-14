"use client";

import { ArrowLeft, ExternalLink, Megaphone, Square } from "lucide-react";
import { useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";
import { toast } from "sonner";
import { Card } from "@/components/ui/card";
import { api } from "@/lib/api-client";
import type {
    CampaignDetail,
    CampaignSummary,
    MarketingPostView,
} from "@/lib/api-types";
import { cn } from "@/lib/cn";
import { errorToast } from "@/lib/error-toast";
import { formatRelative } from "@/lib/format";
import { ROUTES } from "@/lib/routes";
import { useLive } from "@/lib/use-live";
import { WorkingNow } from "./campaign-progress";
import { CAMPAIGN_STATUS, CampaignStatusBadge } from "./campaign-status";
import { CampaignTimeline } from "./campaign-timeline";
import { PostCard } from "./post-card";

function selectCampaign(id: string | null) {
    const url = id
        ? `${ROUTES.marketing}?campaign=${encodeURIComponent(id)}`
        : ROUTES.marketing;
    window.history.pushState(null, "", url);
}

const isLive = (campaign: CampaignSummary) =>
    Boolean(CAMPAIGN_STATUS[campaign.status].live);

function CampaignList({
    campaigns,
    selectedId,
    steps,
}: {
    campaigns: CampaignSummary[];
    selectedId: string | null;
    steps: Record<string, string>;
}) {
    return (
        <ul className="flex flex-col gap-1 p-2">
            {campaigns.map((c) => (
                <li key={c.id}>
                    <button
                        type="button"
                        onClick={() => selectCampaign(c.id)}
                        aria-current={c.id === selectedId ? "true" : undefined}
                        className={cn(
                            "w-full rounded-xl px-3 py-2.5 text-left transition-colors hover:bg-white/80",
                            c.id === selectedId && "bg-white shadow-sm",
                        )}
                    >
                        <span className="line-clamp-2 text-sm font-medium text-ink">
                            {c.title}
                        </span>
                        {isLive(c) && steps[c.id] ? (
                            <span className="mt-1 block truncate text-xs text-muted">
                                {steps[c.id]}
                            </span>
                        ) : null}
                        <span className="mt-1.5 flex items-center justify-between gap-2">
                            <CampaignStatusBadge status={c.status} />
                            <span className="text-[11px] text-faint">
                                {formatRelative(c.updatedAt)}
                            </span>
                        </span>
                    </button>
                </li>
            ))}
        </ul>
    );
}

function StopButton({ campaignId }: { campaignId: string }) {
    const [stopping, setStopping] = useState(false);
    const stop = async () => {
        if (stopping) return;
        setStopping(true);
        try {
            await api(`/api/campaigns/${campaignId}/stop`, { method: "POST" });
            toast.info("Stopping the campaign", {
                description: "The team will stop after the current step.",
            });
        } catch (error) {
            setStopping(false);
            errorToast(error, "Couldn't stop the campaign");
        }
    };
    return (
        <button
            type="button"
            onClick={stop}
            disabled={stopping}
            className="inline-flex items-center gap-1.5 rounded-xl border border-line-strong bg-white/80 px-3 py-1.5 text-xs font-medium text-ink-soft transition-colors hover:border-accent hover:text-accent-ink disabled:opacity-60"
        >
            <Square className="size-3 fill-current" aria-hidden />
            {stopping ? "Stopping…" : "Stop"}
        </button>
    );
}

function CampaignView({
    campaign,
    onApprove,
    approvingId,
}: {
    campaign: CampaignDetail;
    onApprove: (post: MarketingPostView) => void;
    approvingId: string | null;
}) {
    const live = isLive(campaign);
    return (
        <div className="space-y-5">
            <div>
                <button
                    type="button"
                    onClick={() => selectCampaign(null)}
                    className="mb-3 inline-flex items-center gap-1.5 text-xs font-medium text-muted hover:text-ink lg:hidden"
                >
                    <ArrowLeft className="size-3.5" aria-hidden /> All campaigns
                </button>
                <div className="flex flex-wrap items-start justify-between gap-3">
                    <h2 className="min-w-0 text-lg font-semibold">
                        {campaign.title}
                    </h2>
                    <div className="flex items-center gap-2">
                        {live ? (
                            <StopButton
                                key={campaign.id}
                                campaignId={campaign.id}
                            />
                        ) : null}
                        <CampaignStatusBadge status={campaign.status} />
                    </div>
                </div>
                <p className="mt-1 text-xs text-muted">
                    {campaign.publishMode === "auto"
                        ? "Auto-post after review"
                        : "Posts only after your approval"}{" "}
                    · started {formatRelative(campaign.createdAt)}
                </p>
                {campaign.permalink ? (
                    <a
                        href={campaign.permalink}
                        target="_blank"
                        rel="noreferrer"
                        className="mt-2 inline-flex items-center gap-1.5 text-sm font-medium text-primary hover:underline"
                    >
                        View on Instagram{" "}
                        <ExternalLink className="size-3.5" aria-hidden />
                    </a>
                ) : null}
            </div>

            {live ? <WorkingNow events={campaign.events} /> : null}

            {campaign.status === "awaiting_approval" ? (
                <p className="rounded-2xl bg-gold-soft/70 p-4 text-sm text-gold-ink">
                    The post passed review. Check it below, then press{" "}
                    <strong>Approve &amp; publish</strong> to post it.
                </p>
            ) : null}

            {campaign.posts.length ? (
                <section>
                    <h3 className="mb-2 text-sm font-semibold text-ink-soft">
                        {campaign.posts.length > 1 ? "Posts" : "Post"}
                    </h3>
                    <div className="grid gap-4 sm:grid-cols-2">
                        {campaign.posts.map((post) => (
                            <PostCard
                                key={post.id}
                                post={post}
                                onApprove={live ? undefined : onApprove}
                                approving={approvingId === post.id}
                            />
                        ))}
                    </div>
                </section>
            ) : null}

            <section>
                <h3 className="mb-1 flex items-center gap-2 text-sm font-semibold text-ink-soft">
                    Activity
                    {live ? (
                        <span className="inline-flex items-center gap-1 text-[11px] font-medium text-accent-ink">
                            <span className="size-1.5 rounded-full bg-accent motion-safe:animate-pulse" />{" "}
                            Live
                        </span>
                    ) : null}
                </h3>
                <p className="mb-3 text-xs text-muted">
                    Every step the team took: who worked on it, the tools they
                    used and what they told each other.
                </p>
                <CampaignTimeline events={campaign.events} live={live} />
            </section>
        </div>
    );
}

export function CampaignBoard({
    initialCampaigns,
}: {
    initialCampaigns: CampaignSummary[];
}) {
    const selectedId = useSearchParams().get("campaign");
    const [campaigns, setCampaigns] = useState(initialCampaigns);
    const [detail, setDetail] = useState<CampaignDetail | null>(null);
    const [loading, setLoading] = useState(false);
    const [approvingId, setApprovingId] = useState<string | null>(null);
    const [steps, setSteps] = useState<Record<string, string>>({});

    useEffect(() => {
        if (!selectedId) {
            setDetail(null);
            return;
        }
        let ignore = false;
        setLoading(true);
        api<CampaignDetail>(`/api/campaigns/${selectedId}`)
            .then((data) => {
                if (!ignore) setDetail(data);
            })
            .catch((error) => {
                if (!ignore) errorToast(error, "Couldn't open this campaign");
            })
            .finally(() => {
                if (!ignore) setLoading(false);
            });
        return () => {
            ignore = true;
        };
    }, [selectedId]);

    useLive((event) => {
        if (event.type === "campaign_updated") {
            const next = event.campaign;
            setCampaigns((list) => [
                next,
                ...list.filter((c) => c.id !== next.id),
            ]);
            setDetail((d) => (d && d.id === next.id ? { ...d, ...next } : d));
        } else if (event.type === "campaign_event") {
            setSteps((all) => ({
                ...all,
                [event.campaignId]: event.event.summary,
            }));
            setDetail((d) =>
                d &&
                d.id === event.campaignId &&
                !d.events.some((e) => e.id === event.event.id)
                    ? { ...d, events: [...d.events, event.event] }
                    : d,
            );
        } else if (event.type === "post_updated") {
            const post = event.post;
            setDetail((d) => {
                if (!d || post.campaignId !== d.id) return d;
                const exists = d.posts.some((p) => p.id === post.id);
                return {
                    ...d,
                    posts: exists
                        ? d.posts.map((p) => (p.id === post.id ? post : p))
                        : [post, ...d.posts],
                };
            });
        }
    });

    const approve = async (post: MarketingPostView) => {
        if (!detail || approvingId) return;
        setApprovingId(post.id);
        try {
            await api(`/api/campaigns/${detail.id}/approve`, {
                body: { postId: post.id },
            });
            toast.success("Approved", {
                description:
                    "Publishing has started. You'll get a notification when it's live.",
            });
        } catch (error) {
            errorToast(error, "Couldn't approve the post");
        } finally {
            setApprovingId(null);
        }
    };

    if (!campaigns.length) {
        return (
            <Card
                strong
                className="flex flex-col items-center gap-3 px-6 py-16 text-center"
            >
                <span className="grid size-12 place-items-center rounded-2xl bg-gold-soft text-gold-ink">
                    <Megaphone className="size-6" aria-hidden />
                </span>
                <p className="text-lg font-semibold">No campaigns yet</p>
                <p className="max-w-sm text-sm text-muted">
                    Ask the assistant in chat to create an Instagram post. Each
                    request shows up here, and you can follow every step live.
                </p>
            </Card>
        );
    }

    return (
        <div className="flex gap-4">
            <Card
                className={cn(
                    "w-full shrink-0 self-start overflow-hidden p-0 lg:block lg:w-80",
                    selectedId ? "hidden" : "block",
                )}
            >
                <p className="px-4 pt-4 pb-1 text-sm font-semibold text-ink-soft">
                    Campaigns
                </p>
                <CampaignList
                    campaigns={campaigns}
                    selectedId={selectedId}
                    steps={steps}
                />
            </Card>
            <Card
                strong
                className={cn(
                    "min-w-0 flex-1 p-5 lg:block",
                    selectedId ? "block" : "hidden",
                )}
            >
                {loading && !detail ? (
                    <div className="space-y-3">
                        <div className="h-6 w-1/2 animate-pulse rounded-lg bg-white/70" />
                        <div className="h-40 animate-pulse rounded-2xl bg-white/50" />
                    </div>
                ) : detail ? (
                    <CampaignView
                        campaign={detail}
                        onApprove={approve}
                        approvingId={approvingId}
                    />
                ) : (
                    <p className="py-16 text-center text-sm text-muted">
                        Select a campaign to see its post and everything the
                        team did.
                    </p>
                )}
            </Card>
        </div>
    );
}
