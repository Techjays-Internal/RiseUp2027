"use client";

import {
    CheckCheck,
    CircleCheck,
    CircleX,
    Flag,
    type LucideIcon,
    MessagesSquare,
    Play,
    Wrench,
} from "lucide-react";
import { useEffect, useRef } from "react";
import { agentLabel } from "@/lib/agents";
import type { CampaignEventKind, CampaignEventView } from "@/lib/api-types";
import { cn } from "@/lib/cn";

const KIND_ICON: Record<
    CampaignEventKind,
    { icon: LucideIcon; className: string }
> = {
    agent_started: {
        icon: Play,
        className: "bg-primary-soft text-primary-strong",
    },
    agent_finished: {
        icon: CheckCheck,
        className: "bg-primary-soft text-primary-strong",
    },
    tool_called: { icon: Wrench, className: "bg-surface-muted text-ink-soft" },
    tool_result: {
        icon: CircleCheck,
        className: "bg-success-soft text-success-ink",
    },
    message: { icon: MessagesSquare, className: "bg-gold-soft text-gold-ink" },
    status: { icon: Flag, className: "bg-accent-soft text-accent-ink" },
};

const time = (iso: string) =>
    new Intl.DateTimeFormat("en-IN", {
        hour: "2-digit",
        minute: "2-digit",
        second: "2-digit",
    }).format(new Date(iso));

const duration = (ms?: number) =>
    ms === undefined
        ? null
        : ms < 1000
          ? `${ms} ms`
          : `${(ms / 1000).toFixed(1)} s`;

function EventRow({ event }: { event: CampaignEventView }) {
    const failed = event.kind === "tool_result" && event.ok === false;
    const { icon: Icon, className } = failed
        ? { icon: CircleX, className: "bg-accent-soft text-accent-ink" }
        : KIND_ICON[event.kind];
    return (
        <li
            className="relative flex gap-3 py-2"
            style={{ paddingLeft: `${event.depth * 20}px` }}
        >
            <span
                className={cn(
                    "z-10 grid size-7 shrink-0 place-items-center rounded-full",
                    className,
                )}
            >
                <Icon className="size-3.5" aria-hidden />
            </span>
            <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-x-2 gap-y-0.5">
                    <span className="rounded-md bg-white/80 px-1.5 py-0.5 text-[11px] font-medium text-ink-soft">
                        {agentLabel(event.agent)}
                    </span>
                    <span
                        className={cn(
                            "text-sm",
                            failed ? "text-accent-ink" : "text-ink",
                        )}
                    >
                        {event.summary}
                    </span>
                </div>
                <div className="mt-0.5 flex gap-2 text-[11px] text-faint">
                    <time dateTime={event.at}>{time(event.at)}</time>
                    {duration(event.durationMs) ? (
                        <span>· {duration(event.durationMs)}</span>
                    ) : null}
                </div>
                {event.detail ? (
                    <details className="group mt-1.5">
                        <summary className="cursor-pointer text-xs font-medium text-primary select-none hover:underline">
                            {event.kind === "message"
                                ? "Show message"
                                : "Show details"}
                        </summary>
                        <pre className="mt-1.5 max-h-72 overflow-auto rounded-xl bg-white/80 p-3 text-xs whitespace-pre-wrap break-words text-ink-soft">
                            {event.detail}
                        </pre>
                    </details>
                ) : null}
            </div>
        </li>
    );
}

const FOLLOW_THRESHOLD_PX = 80;

export function CampaignTimeline({
    events,
    live,
}: {
    events: CampaignEventView[];
    live: boolean;
}) {
    const box = useRef<HTMLDivElement>(null);
    const following = useRef(true);
    const count = events.length;

    useEffect(() => {
        const el = box.current;
        if (el && live && following.current && count)
            el.scrollTop = el.scrollHeight;
    }, [count, live]);

    const onScroll = () => {
        const el = box.current;
        if (el)
            following.current =
                el.scrollHeight - el.scrollTop - el.clientHeight <
                FOLLOW_THRESHOLD_PX;
    };

    if (!events.length) {
        return (
            <p className="py-6 text-center text-sm text-muted">
                {live ? "Starting…" : "No activity recorded."}
            </p>
        );
    }
    return (
        <div
            ref={box}
            onScroll={onScroll}
            className="h-[28rem] overflow-y-auto overscroll-contain rounded-2xl bg-white/40 px-3 py-2 ring-1 ring-line/60"
        >
            <ol className="relative before:absolute before:top-4 before:bottom-4 before:left-3.5 before:w-px before:bg-line">
                {events.map((event) => (
                    <EventRow key={event.id} event={event} />
                ))}
                {live ? (
                    <li className="flex items-center gap-3 py-2 text-sm text-muted">
                        <span className="z-10 grid size-7 place-items-center rounded-full bg-white">
                            <span className="size-2 rounded-full bg-accent motion-safe:animate-pulse" />
                        </span>
                        Working…
                    </li>
                ) : null}
            </ol>
        </div>
    );
}
