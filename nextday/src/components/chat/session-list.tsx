"use client";

import { MessageSquare, Plus, Trash2 } from "lucide-react";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import type { ChatSummary } from "@/lib/api-types";
import { cn } from "@/lib/cn";
import { formatRelative } from "@/lib/format";

function SessionRow({
    session,
    active,
    onOpen,
    onDelete,
}: {
    session: ChatSummary;
    active: boolean;
    onOpen: (id: string) => void;
    onDelete: (id: string) => Promise<void>;
}) {
    const [confirming, setConfirming] = useState(false);
    const [deleting, setDeleting] = useState(false);

    if (confirming) {
        return (
            <div className="flex items-center gap-2 rounded-xl bg-white/90 px-2.5 py-2 ring-1 ring-line">
                <p className="min-w-0 flex-1 truncate text-xs text-ink-soft">
                    Delete this chat?
                </p>
                <button
                    type="button"
                    disabled={deleting}
                    onClick={async () => {
                        setDeleting(true);
                        await onDelete(session.id);
                        setDeleting(false);
                        setConfirming(false);
                    }}
                    className="rounded-lg bg-primary px-2.5 py-1 text-xs font-medium text-gold hover:bg-primary-strong disabled:opacity-60"
                >
                    {deleting ? "Deleting…" : "Delete"}
                </button>
                <button
                    type="button"
                    disabled={deleting}
                    onClick={() => setConfirming(false)}
                    className="rounded-lg px-2 py-1 text-xs text-muted hover:bg-surface-muted hover:text-ink"
                >
                    Cancel
                </button>
            </div>
        );
    }

    return (
        <div
            className={cn(
                "group flex items-center gap-1 rounded-xl transition-colors",
                active
                    ? "bg-primary text-gold"
                    : "text-ink-soft hover:bg-white/70",
            )}
        >
            <button
                type="button"
                onClick={() => onOpen(session.id)}
                aria-current={active ? "page" : undefined}
                className="min-w-0 flex-1 px-3 py-2 text-left"
            >
                <p className="truncate text-sm font-medium">{session.title}</p>
                <p
                    className={cn(
                        "mt-0.5 text-[11px]",
                        active ? "text-gold/70" : "text-faint",
                    )}
                >
                    {formatRelative(session.updatedAt)}
                </p>
            </button>
            <button
                type="button"
                onClick={() => setConfirming(true)}
                aria-label={`Delete “${session.title}”`}
                className={cn(
                    "mr-1.5 grid size-7 shrink-0 place-items-center rounded-lg transition-opacity",
                    active
                        ? "text-gold/80 hover:bg-white/10 hover:text-gold"
                        : "text-faint opacity-0 group-hover:opacity-100 hover:bg-white hover:text-ink focus-visible:opacity-100",
                )}
            >
                <Trash2 className="size-3.5" aria-hidden />
            </button>
        </div>
    );
}

export function SessionList({
    sessions,
    activeId,
    onNew,
    onOpen,
    onDelete,
}: {
    sessions: ChatSummary[];
    activeId: string | null;
    onNew: () => void;
    onOpen: (id: string) => void;
    onDelete: (id: string) => Promise<void>;
}) {
    return (
        <>
            <div className="p-3">
                <Button
                    className="w-full"
                    icon={<Plus className="size-4" aria-hidden />}
                    onClick={onNew}
                >
                    New chat
                </Button>
            </div>
            <nav
                aria-label="Chats"
                className="min-h-0 flex-1 space-y-0.5 overflow-y-auto px-2 pb-3"
            >
                {sessions.length === 0 ? (
                    <div className="px-3 py-10 text-center">
                        <MessageSquare
                            className="mx-auto size-5 text-faint"
                            aria-hidden
                        />
                        <p className="mt-2 text-xs text-muted">
                            Your chats will appear here.
                        </p>
                    </div>
                ) : (
                    <>
                        <p className="px-3 pt-1 pb-1.5 text-[11px] font-medium tracking-wide text-faint uppercase">
                            Recent
                        </p>
                        {sessions.map((s) => (
                            <SessionRow
                                key={s.id}
                                session={s}
                                active={s.id === activeId}
                                onOpen={onOpen}
                                onDelete={onDelete}
                            />
                        ))}
                    </>
                )}
            </nav>
        </>
    );
}
