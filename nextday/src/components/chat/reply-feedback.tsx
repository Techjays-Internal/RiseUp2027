"use client";

import { ThumbsDown, ThumbsUp } from "lucide-react";
import { useState } from "react";
import type { ChatMessage } from "@/lib/api-types";
import { cn } from "@/lib/cn";

type Rating = "up" | "down";

export function ReplyFeedback({
    feedback,
    onRate,
}: {
    feedback?: ChatMessage["feedback"];
    onRate: (rating: Rating | null, note?: string) => Promise<void>;
}) {
    const [asking, setAsking] = useState(false);
    const [note, setNote] = useState("");
    const [busy, setBusy] = useState(false);

    const rate = async (rating: Rating | null, withNote?: string) => {
        setBusy(true);
        try {
            await onRate(rating, withNote);
            setAsking(false);
            setNote("");
        } finally {
            setBusy(false);
        }
    };

    const button = (rating: Rating) => {
        const Icon = rating === "up" ? ThumbsUp : ThumbsDown;
        const active = feedback?.rating === rating;
        return (
            <button
                type="button"
                disabled={busy}
                aria-pressed={active}
                aria-label={rating === "up" ? "Helpful" : "Not helpful"}
                onClick={() => {
                    if (active) rate(null);
                    else if (rating === "down") setAsking(true);
                    else rate("up");
                }}
                className={cn(
                    "grid size-6 place-items-center rounded-md transition-colors hover:bg-surface-muted hover:text-ink disabled:opacity-50",
                    active
                        ? rating === "up"
                            ? "text-success-ink"
                            : "text-accent-ink"
                        : "text-faint",
                )}
            >
                <Icon className="size-3.5" aria-hidden />
            </button>
        );
    };

    return (
        <div className="mt-1 pl-1">
            <div className="flex items-center gap-0.5">
                {button("up")}
                {button("down")}
                {feedback?.note && (
                    <span className="ml-1 truncate text-[11px] text-faint">
                        “{feedback.note}”
                    </span>
                )}
            </div>
            {asking && (
                <form
                    onSubmit={(e) => {
                        e.preventDefault();
                        rate("down", note.trim() || undefined);
                    }}
                    className="mt-1.5 flex max-w-md items-center gap-2"
                >
                    <input
                        value={note}
                        onChange={(e) => setNote(e.target.value)}
                        maxLength={500}
                        placeholder="What was wrong? (optional)"
                        aria-label="What was wrong with this reply"
                        className="h-8 min-w-0 flex-1 rounded-lg border border-line bg-white px-2.5 text-xs outline-none focus:border-primary"
                    />
                    <button
                        type="submit"
                        disabled={busy}
                        className="h-8 rounded-lg bg-primary px-3 text-xs font-medium text-gold hover:bg-primary-strong disabled:opacity-60"
                    >
                        Send
                    </button>
                    <button
                        type="button"
                        onClick={() => setAsking(false)}
                        className="h-8 rounded-lg px-2 text-xs text-muted hover:text-ink"
                    >
                        Cancel
                    </button>
                </form>
            )}
        </div>
    );
}
