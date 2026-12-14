"use client";

import { useEffect, useRef } from "react";
import { Card } from "@/components/ui/card";
import { formatRelative } from "@/lib/format";
import type { ProcurementEventView } from "@/lib/procurement";
import { EVENT_LABELS } from "./run-state";

export function ActivityLog({
    events,
    live,
}: {
    events: ProcurementEventView[];
    live: boolean;
}) {
    const box = useRef<HTMLOListElement>(null);
    useEffect(() => {
        const el = box.current;
        if (!live || !el || !events.length) return;
        if (el.scrollHeight - el.scrollTop - el.clientHeight < 80)
            el.scrollTop = el.scrollHeight;
    }, [events, live]);
    return (
        <Card strong className="p-5">
            <h2 className="mb-3 text-base font-semibold text-ink">Activity</h2>
            <ol ref={box} className="h-80 space-y-2 overflow-y-auto pr-1">
                {events.map((e) => (
                    <li key={e.seq} className="flex items-start gap-2 text-xs">
                        <span
                            className="mt-1.5 size-1.5 shrink-0 rounded-full bg-accent"
                            aria-hidden
                        />
                        <span className="flex-1 text-ink-soft">
                            {EVENT_LABELS[e.type](e.data)}
                        </span>
                        <span className="shrink-0 text-faint">
                            {formatRelative(e.at)}
                        </span>
                    </li>
                ))}
            </ol>
        </Card>
    );
}
