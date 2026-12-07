import {
    ArrowUpRight,
    Code2,
    Megaphone,
    ShieldCheck,
    ShoppingCart,
    TriangleAlert,
    Wrench,
} from "lucide-react";
import Link from "next/link";
import { PostCard } from "@/components/marketing/post-card";
import type { ChatMessage, MarketingPostView } from "@/lib/api-types";
import type { DatasetView } from "@/lib/datasets";
import { ROUTES } from "@/lib/routes";
import { AttachedFiles } from "./attachment-picker";
import { Markdown } from "./markdown";
import { ReplyFeedback } from "./reply-feedback";
import { AssistantAvatar } from "./typing-indicator";

const TOOL_LABELS: Record<string, string> = {
    remember: "Saved to memory",
    forget: "Removed a memory",
    search_memory: "Checked memory",
    save_profile: "Updated profile",
    complete_onboarding: "Finished setup",
    marketing: "Marketing campaign",
    start_procurement: "Started procurement",
    procurement_status: "Checked procurement",
    data_analyst: "Analysed your sales data",
    skills: "Used a skill",
};

export function ChatMessageBubble({
    message,
    posts,
    datasets = [],
    onRate,
}: {
    message: ChatMessage;
    posts?: Record<string, MarketingPostView>;
    datasets?: DatasetView[];
    onRate?: (rating: "up" | "down" | null, note?: string) => Promise<void>;
}) {
    const guardrails = message.guardrails ?? [];
    const blocked = guardrails.some(
        (g) => g === "prompt_injection" || g === "secret_request",
    );
    const attached = (message.postIds ?? []).flatMap((id) =>
        posts?.[id] ? [posts[id]] : [],
    );
    if (message.role === "user") {
        return (
            <div className="flex flex-col items-end motion-safe:animate-[nd-fade_250ms_ease-out_both]">
                {message.datasetIds?.length ? (
                    <div className="max-w-[80%] [&>div]:justify-end [&>div]:px-0 [&>div]:pb-1.5">
                        <AttachedFiles
                            datasets={datasets}
                            selected={message.datasetIds}
                        />
                    </div>
                ) : null}
                <p className="max-w-[80%] rounded-2xl rounded-br-md bg-primary px-4 py-2.5 text-sm whitespace-pre-wrap text-gold">
                    {message.content}
                </p>
            </div>
        );
    }
    return (
        <div className="flex items-start gap-2.5 motion-safe:animate-[nd-fade_300ms_ease-out_both]">
            <AssistantAvatar />
            <div className="min-w-0 max-w-[85%]">
                <Markdown className="rounded-2xl rounded-tl-md bg-white/85 px-4 py-2.5 text-sm leading-relaxed text-ink-soft shadow-sm">
                    {message.content}
                </Markdown>
                {guardrails.includes("ungrounded_numbers") && (
                    <p className="mt-2 flex items-start gap-1.5 rounded-xl bg-accent-soft px-3 py-2 text-xs text-accent-ink">
                        <TriangleAlert
                            className="mt-0.5 size-3.5 shrink-0"
                            aria-hidden
                        />
                        Some figures in this answer couldn't be matched to your
                        data. Please double-check them before acting on them.
                    </p>
                )}
                {blocked && (
                    <p className="mt-1 flex items-center gap-1 pl-1 text-[11px] text-faint">
                        <ShieldCheck className="size-3" aria-hidden />
                        Safety check
                    </p>
                )}
                {message.chartIds?.map((id) => (
                    <a
                        key={id}
                        href={`/api/charts/${id}`}
                        target="_blank"
                        rel="noreferrer"
                        className="mt-3 block overflow-hidden rounded-2xl border border-line bg-white shadow-sm"
                    >
                        {/* biome-ignore lint/performance/noImgElement: authenticated PNG from the API, not a static asset */}
                        <img
                            src={`/api/charts/${id}`}
                            alt="Chart of your sales data"
                            className="h-auto w-full"
                            loading="lazy"
                        />
                    </a>
                ))}
                {message.code?.length ? (
                    <details className="mt-2 rounded-xl border border-line bg-white/70 text-xs">
                        <summary className="flex cursor-pointer items-center gap-1.5 px-3 py-2 text-muted select-none hover:text-ink">
                            <Code2 className="size-3.5" aria-hidden />
                            Show the analysis code ({message.code.length})
                        </summary>
                        {message.code.map((code) => (
                            <pre
                                key={code}
                                className="overflow-x-auto border-t border-line px-3 py-2 font-mono text-[11px] leading-relaxed text-ink-soft"
                            >
                                {code}
                            </pre>
                        ))}
                    </details>
                ) : null}
                {message.toolsUsed?.length ? (
                    <p className="mt-1 flex items-center gap-1 pl-1 text-[11px] text-faint">
                        <Wrench className="size-3" aria-hidden />
                        {message.toolsUsed
                            .map((t) => TOOL_LABELS[t] ?? t)
                            .join(" · ")}
                    </p>
                ) : null}
                {onRate && !blocked && (
                    <ReplyFeedback
                        feedback={message.feedback}
                        onRate={onRate}
                    />
                )}
                {message.campaignIds?.map((id) => (
                    <Link
                        key={id}
                        href={`${ROUTES.marketing}?campaign=${id}`}
                        className="mt-3 flex items-center gap-3 rounded-2xl bg-white/85 px-4 py-3 shadow-sm transition-colors hover:bg-white"
                    >
                        <span className="grid size-9 shrink-0 place-items-center rounded-xl bg-gold-soft text-gold-ink">
                            <Megaphone className="size-4" aria-hidden />
                        </span>
                        <span className="min-w-0 flex-1">
                            <span className="block text-sm font-medium text-ink">
                                Campaign started
                            </span>
                            <span className="block text-xs text-muted">
                                Follow every step live in Marketing
                            </span>
                        </span>
                        <ArrowUpRight
                            className="size-4 text-primary"
                            aria-hidden
                        />
                    </Link>
                ))}
                {message.procurementRunIds?.map((id) => (
                    <Link
                        key={id}
                        href={ROUTES.procurementRun(id)}
                        className="mt-3 flex items-center gap-3 rounded-2xl bg-white/85 px-4 py-3 shadow-sm transition-colors hover:bg-white"
                    >
                        <span className="grid size-9 shrink-0 place-items-center rounded-xl bg-gold-soft text-gold-ink">
                            <ShoppingCart className="size-4" aria-hidden />
                        </span>
                        <span className="min-w-0 flex-1">
                            <span className="block text-sm font-medium text-ink">
                                Procurement started
                            </span>
                            <span className="block text-xs text-muted">
                                Watch every seller conversation live
                            </span>
                        </span>
                        <ArrowUpRight
                            className="size-4 text-primary"
                            aria-hidden
                        />
                    </Link>
                ))}
                {attached.length ? (
                    <div className="mt-3 grid gap-3 sm:grid-cols-2">
                        {attached.map((post) => (
                            <PostCard
                                key={post.id}
                                post={post}
                                compact
                                reviewHref={
                                    post.campaignId
                                        ? `${ROUTES.marketing}?campaign=${post.campaignId}`
                                        : ROUTES.marketing
                                }
                            />
                        ))}
                    </div>
                ) : null}
            </div>
        </div>
    );
}
