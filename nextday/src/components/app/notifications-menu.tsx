"use client";

import {
    Bell,
    BellOff,
    CheckCircle2,
    Info,
    TriangleAlert,
    X,
} from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { api } from "@/lib/api-client";
import type {
    NotificationListResponse,
    NotificationTone,
    NotificationView,
} from "@/lib/api-types";
import { cn } from "@/lib/cn";
import { errorToast } from "@/lib/error-toast";
import { formatRelative } from "@/lib/format";
import { useLive } from "@/lib/use-live";
import { useCloseOnNavigate, useDismiss } from "./use-dismiss";

const TONE_ICON: Record<
    NotificationTone,
    { icon: typeof Info; className: string }
> = {
    success: {
        icon: CheckCircle2,
        className: "bg-success-soft text-success-ink",
    },
    info: { icon: Info, className: "bg-primary-soft text-primary-strong" },
    warning: {
        icon: TriangleAlert,
        className: "bg-accent-soft text-accent-ink",
    },
};

const isExternal = (href: string) => /^https?:\/\//.test(href);

function NotificationItem({
    item,
    onOpen,
    onDismiss,
}: {
    item: NotificationView;
    onOpen: () => void;
    onDismiss: (item: NotificationView) => void;
}) {
    const { icon: Icon, className } = TONE_ICON[item.tone];
    const body = (
        <>
            <span
                className={cn(
                    "grid size-8 shrink-0 place-items-center rounded-full",
                    className,
                )}
            >
                <Icon className="size-4" aria-hidden />
            </span>
            <span className="min-w-0 flex-1">
                <span className="flex items-center gap-2">
                    <span className="truncate text-sm font-medium text-ink">
                        {item.title}
                    </span>
                    {!item.read && (
                        <span className="size-1.5 shrink-0 rounded-full bg-accent">
                            <span className="sr-only">New</span>
                        </span>
                    )}
                </span>
                {item.body ? (
                    <span className="line-clamp-2 text-xs text-muted">
                        {item.body}
                    </span>
                ) : null}
                <span className="text-[11px] text-faint">
                    {formatRelative(item.createdAt)}
                </span>
            </span>
        </>
    );
    const classes =
        "flex gap-3 rounded-xl py-2.5 pr-9 pl-3 text-left transition-colors hover:bg-surface-muted";
    const content = !item.href ? (
        <div className={classes}>{body}</div>
    ) : isExternal(item.href) ? (
        <a
            href={item.href}
            target="_blank"
            rel="noreferrer"
            className={classes}
            onClick={onOpen}
        >
            {body}
        </a>
    ) : (
        <Link href={item.href} className={classes} onClick={onOpen}>
            {body}
        </Link>
    );
    return (
        <div className="group relative">
            {content}
            <button
                type="button"
                onClick={() => onDismiss(item)}
                aria-label={`Dismiss: ${item.title}`}
                className="absolute top-2 right-2 grid size-7 place-items-center rounded-lg text-faint opacity-60 transition hover:bg-line/70 hover:text-ink group-hover:opacity-100 focus-visible:opacity-100"
            >
                <X className="size-3.5" aria-hidden />
            </button>
        </div>
    );
}

export function NotificationsMenu() {
    const [open, setOpen] = useState(false);
    const [items, setItems] = useState<NotificationView[]>([]);
    const [unread, setUnread] = useState(0);
    const ref = useRef<HTMLDivElement>(null);
    const close = useCallback(() => setOpen(false), []);
    useDismiss(ref, open, close);
    useCloseOnNavigate(close);

    useEffect(() => {
        api<NotificationListResponse>("/api/notifications")
            .then((data) => {
                setItems(data.notifications);
                setUnread(data.unread);
            })
            .catch(() => undefined);
    }, []);

    useLive((event) => {
        if (event.type !== "notification") return;
        setItems((list) =>
            [
                event.notification,
                ...list.filter((n) => n.id !== event.notification.id),
            ].slice(0, 20),
        );
        setUnread(event.unread);
        const show =
            event.notification.tone === "success"
                ? toast.success
                : event.notification.tone === "warning"
                  ? toast.warning
                  : toast.info;
        show(event.notification.title, {
            description: event.notification.body,
        });
    });

    const dismiss = async (item: NotificationView) => {
        const previous = items;
        setItems((list) => list.filter((n) => n.id !== item.id));
        if (!item.read) setUnread((count) => Math.max(0, count - 1));
        try {
            const result = await api<{ unread: number }>(
                `/api/notifications/${item.id}`,
                { method: "DELETE" },
            );
            setUnread(result.unread);
        } catch (error) {
            setItems(previous);
            errorToast(error, "Couldn't dismiss the notification");
        }
    };

    const toggle = () => {
        setOpen((value) => !value);
        if (!open && unread) {
            setUnread(0);
            setItems((list) => list.map((n) => ({ ...n, read: true })));
            api("/api/notifications/read", { method: "POST" }).catch(
                () => undefined,
            );
        }
    };

    return (
        <div ref={ref} className="relative">
            <button
                type="button"
                onClick={toggle}
                aria-label={
                    unread ? `Notifications, ${unread} new` : "Notifications"
                }
                aria-expanded={open}
                aria-haspopup="dialog"
                className={cn(
                    "relative grid size-10 place-items-center rounded-xl text-ink-soft transition-colors hover:bg-white/70 hover:text-ink",
                    open && "bg-white/80 text-ink",
                )}
            >
                <Bell className="size-[18px]" aria-hidden />
                {unread > 0 && (
                    <span className="absolute top-1.5 right-1.5 grid min-w-4 place-items-center rounded-full bg-accent px-1 text-[10px] leading-4 font-semibold text-white">
                        {unread > 9 ? "9+" : unread}
                    </span>
                )}
            </button>

            {open && (
                <div
                    role="dialog"
                    aria-label="Notifications"
                    className="absolute right-0 z-50 mt-2 border border-line bg-surface shadow-xl shadow-primary/15 w-80 origin-top-right rounded-2xl p-2 motion-safe:animate-[nd-fade_160ms_ease-out_both]"
                >
                    <div className="mb-1 flex items-center justify-between border-b border-line px-3 pt-2 pb-2.5">
                        <p className="font-medium">Notifications</p>
                    </div>
                    {items.length ? (
                        <div className="flex max-h-96 flex-col gap-0.5 overflow-y-auto">
                            {items.map((item) => (
                                <NotificationItem
                                    key={item.id}
                                    item={item}
                                    onOpen={close}
                                    onDismiss={dismiss}
                                />
                            ))}
                        </div>
                    ) : (
                        <div className="flex flex-col items-center gap-2 rounded-xl bg-surface-muted/70 px-6 py-8 text-center">
                            <span className="grid size-10 place-items-center rounded-full bg-white text-faint">
                                <BellOff className="size-5" aria-hidden />
                            </span>
                            <p className="text-sm font-medium">
                                You're all caught up
                            </p>
                            <p className="text-xs text-muted">
                                Campaign updates and alerts will appear here.
                            </p>
                        </div>
                    )}
                </div>
            )}
        </div>
    );
}
