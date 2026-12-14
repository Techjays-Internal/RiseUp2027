import { ArrowUpRight, CheckCircle2, ExternalLink, Send } from "lucide-react";
import Link from "next/link";
import { Badge, type BadgeTone } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import type { MarketingPostView, PostStatus } from "@/lib/api-types";
import { cn } from "@/lib/cn";

const STATUS: Record<PostStatus, { label: string; tone: BadgeTone }> = {
    draft: { label: "Draft", tone: "neutral" },
    approved: { label: "Approved", tone: "primary" },
    publishing: { label: "Publishing", tone: "primary" },
    published: { label: "Published", tone: "success" },
    failed: { label: "Not published", tone: "accent" },
};

export function svgDataUrl(svg: string) {
    return `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}`;
}

export function PostCard({
    post,
    onApprove,
    approving,
    compact,
    reviewHref,
}: {
    post: MarketingPostView;
    onApprove?: (post: MarketingPostView) => void;
    approving?: boolean;
    compact?: boolean;
    reviewHref?: string;
}) {
    const status = STATUS[post.status];
    const canApprove =
        onApprove &&
        (post.status === "draft" || post.status === "failed") &&
        post.review?.approved;
    return (
        <article
            className={cn(
                "overflow-hidden rounded-2xl border border-line bg-white/90 shadow-sm",
                compact ? "max-w-sm" : "",
            )}
        >
            {post.svg ? (
                // biome-ignore lint/performance/noImgElement: inline SVG data URL rendered as a sandboxed image
                <img
                    src={svgDataUrl(post.svg)}
                    alt={post.altText ?? "Post image"}
                    className="aspect-square w-full bg-surface-muted object-cover"
                />
            ) : null}
            <div className="space-y-2.5 p-4">
                <div className="flex items-center justify-between gap-2">
                    <Badge tone={status.tone}>{status.label}</Badge>
                    {post.review?.approved ? (
                        <span className="inline-flex items-center gap-1 text-xs text-success-ink">
                            <CheckCircle2 className="size-3.5" aria-hidden />{" "}
                            Passed review
                        </span>
                    ) : null}
                </div>
                <p className="text-sm whitespace-pre-wrap text-ink-soft">
                    {post.caption}
                </p>
                {post.hashtags.length ? (
                    <p className="text-xs break-words text-primary">
                        {post.hashtags.join(" ")}
                    </p>
                ) : null}
                {post.status === "failed" && post.error ? (
                    <p className="text-xs text-accent-ink">{post.error}</p>
                ) : null}
                {post.permalink ? (
                    <a
                        href={post.permalink}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1 text-sm font-medium text-primary hover:underline"
                    >
                        View on Instagram{" "}
                        <ExternalLink className="size-3.5" aria-hidden />
                    </a>
                ) : null}
                {canApprove ? (
                    <Button
                        size="sm"
                        className="w-full"
                        loading={approving}
                        icon={<Send className="size-4" aria-hidden />}
                        onClick={() => onApprove(post)}
                    >
                        Approve &amp; publish
                    </Button>
                ) : null}
                {!canApprove && reviewHref ? (
                    <Link
                        href={reviewHref}
                        className="inline-flex items-center gap-1 text-sm font-medium text-primary hover:underline"
                    >
                        {post.status === "draft" || post.status === "failed"
                            ? "Review & approve in Marketing"
                            : "View campaign"}
                        <ArrowUpRight className="size-3.5" aria-hidden />
                    </Link>
                ) : null}
            </div>
        </article>
    );
}
