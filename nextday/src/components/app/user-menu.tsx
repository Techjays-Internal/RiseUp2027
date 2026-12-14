"use client";

import { ChevronDown, LogOut } from "lucide-react";
import { useRouter } from "next/navigation";
import { useCallback, useRef, useState } from "react";
import { toast } from "sonner";
import { ApiClientError, api } from "@/lib/api-client";
import { cn } from "@/lib/cn";
import { ROUTES } from "@/lib/routes";
import { useCloseOnNavigate, useDismiss } from "./use-dismiss";

export function UserMenu({ email }: { email: string }) {
    const router = useRouter();
    const [open, setOpen] = useState(false);
    const [signingOut, setSigningOut] = useState(false);
    const ref = useRef<HTMLDivElement>(null);
    const close = useCallback(() => setOpen(false), []);
    useDismiss(ref, open, close);
    useCloseOnNavigate(close);

    const name = email.split("@")[0];
    const initial = name.charAt(0).toUpperCase();

    const signOut = async () => {
        setSigningOut(true);
        try {
            await api<void>("/api/auth/sign-out", { method: "POST" });
            setOpen(false);
            setSigningOut(false);
            router.replace(ROUTES.home);
            router.refresh();
        } catch (error) {
            setSigningOut(false);
            toast.error("Couldn't sign you out", {
                description:
                    error instanceof ApiClientError
                        ? error.message
                        : "Please try again.",
            });
        }
    };

    return (
        <div ref={ref} className="relative">
            <button
                type="button"
                onClick={() => setOpen((v) => !v)}
                aria-expanded={open}
                aria-haspopup="menu"
                aria-label="Account menu"
                className={cn(
                    "flex h-10 items-center gap-2 rounded-xl py-1 pr-2 pl-1 transition-colors hover:bg-white/70",
                    open && "bg-white/80",
                )}
            >
                <span className="grid size-8 place-items-center rounded-lg bg-primary text-sm font-semibold text-gold">
                    {initial}
                </span>
                <span className="hidden max-w-32 truncate text-sm font-medium sm:block">
                    {name}
                </span>
                <ChevronDown
                    className={cn(
                        "size-4 text-muted transition-transform",
                        open && "rotate-180",
                    )}
                    aria-hidden
                />
            </button>

            {open && (
                <div
                    role="menu"
                    aria-label="Account"
                    className="absolute right-0 z-50 mt-2 border border-line bg-surface shadow-xl shadow-primary/15 w-64 origin-top-right rounded-2xl p-2 motion-safe:animate-[nd-fade_160ms_ease-out_both]"
                >
                    <div className="flex items-center gap-3 px-2.5 pt-1.5 pb-3">
                        <span className="grid size-10 shrink-0 place-items-center rounded-xl bg-primary font-semibold text-gold">
                            {initial}
                        </span>
                        <div className="min-w-0">
                            <p className="truncate text-sm font-medium">
                                {name}
                            </p>
                            <p className="truncate text-xs text-muted">
                                {email}
                            </p>
                        </div>
                    </div>
                    <div className="border-t border-line pt-2">
                        <button
                            type="button"
                            role="menuitem"
                            onClick={signOut}
                            disabled={signingOut}
                            className="flex w-full items-center gap-2.5 rounded-xl px-2.5 py-2 text-sm text-ink-soft transition-colors hover:bg-surface-muted hover:text-ink disabled:opacity-60"
                        >
                            <LogOut className="size-4" aria-hidden />
                            {signingOut ? "Signing out…" : "Sign out"}
                        </button>
                    </div>
                </div>
            )}
        </div>
    );
}
