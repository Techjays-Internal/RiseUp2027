"use client";

import mark from "@public/logo-mark.png";
import wordmark from "@public/logo-wordmark.png";
import { PanelLeftClose, PanelLeftOpen, X } from "lucide-react";
import Image from "next/image";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { cn } from "@/lib/cn";
import { APP_NAV } from "@/lib/nav";
import { APP_NAME, ROUTES } from "@/lib/routes";
import { NavProgress } from "./nav-progress";

function isActive(pathname: string, href: string) {
    return href === ROUTES.dashboard
        ? pathname === href
        : pathname.startsWith(href);
}

export function Sidebar({
    collapsed,
    onToggle,
    mobileOpen,
    onMobileClose,
}: {
    collapsed: boolean;
    onToggle: () => void;
    mobileOpen: boolean;
    onMobileClose: () => void;
}) {
    const pathname = usePathname();

    const nav = (compact: boolean) => (
        <nav aria-label="Main" className="mt-6 flex flex-col gap-1">
            {APP_NAV.map(({ href, label, icon: Icon }) => {
                const active = isActive(pathname, href);
                return (
                    <Link
                        key={href}
                        href={href}
                        onClick={onMobileClose}
                        title={compact ? label : undefined}
                        aria-current={active ? "page" : undefined}
                        className={cn(
                            "flex h-11 items-center gap-3 rounded-xl px-3 text-sm font-medium transition-colors",
                            compact && "justify-center px-0",
                            active
                                ? "bg-primary text-gold shadow-[0_6px_16px_-8px_rgb(91_70_50/0.6)]"
                                : "text-ink-soft hover:bg-white/70 hover:text-ink",
                        )}
                    >
                        <Icon className="size-[18px] shrink-0" aria-hidden />
                        <span className={cn(compact && "sr-only")}>
                            {label}
                        </span>
                        <NavProgress />
                    </Link>
                );
            })}
        </nav>
    );

    return (
        <>
            <aside
                className={cn(
                    "glass sticky top-4 hidden h-[calc(100dvh-2rem)] shrink-0 flex-col rounded-2xl p-3 transition-[width] duration-300 ease-out lg:flex",
                    collapsed ? "w-[72px]" : "w-60",
                )}
            >
                <Link
                    href={ROUTES.dashboard}
                    aria-label={`${APP_NAME} home`}
                    className={cn(
                        "flex h-10 items-center",
                        collapsed ? "justify-center" : "px-2",
                    )}
                >
                    {collapsed ? (
                        <Image
                            src={mark}
                            alt={APP_NAME}
                            className="size-9 rounded-[10px]"
                        />
                    ) : (
                        <Image
                            src={wordmark}
                            alt={APP_NAME}
                            className="h-7 w-auto"
                        />
                    )}
                </Link>
                {nav(collapsed)}
                <button
                    type="button"
                    onClick={onToggle}
                    aria-label={
                        collapsed ? "Expand sidebar" : "Collapse sidebar"
                    }
                    title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
                    className={cn(
                        "mt-auto flex h-10 items-center gap-3 rounded-xl px-3 text-sm text-muted transition-colors hover:bg-white/70 hover:text-ink",
                        collapsed && "justify-center px-0",
                    )}
                >
                    {collapsed ? (
                        <PanelLeftOpen className="size-[18px]" aria-hidden />
                    ) : (
                        <>
                            <PanelLeftClose
                                className="size-[18px]"
                                aria-hidden
                            />{" "}
                            Collapse
                        </>
                    )}
                </button>
            </aside>

            <div
                className={cn(
                    "fixed inset-0 z-40 bg-ink/20 backdrop-blur-sm transition-opacity lg:hidden",
                    mobileOpen
                        ? "opacity-100"
                        : "pointer-events-none opacity-0",
                )}
                onClick={onMobileClose}
                aria-hidden
            />
            <aside
                aria-label="Menu"
                className={cn(
                    "glass-strong fixed inset-y-3 left-3 z-50 flex w-64 flex-col rounded-2xl p-3 transition-transform duration-300 ease-out lg:hidden",
                    mobileOpen
                        ? "translate-x-0"
                        : "-translate-x-[calc(100%+1rem)]",
                )}
                inert={!mobileOpen}
            >
                <div className="flex h-10 items-center justify-between px-2">
                    <Image
                        src={wordmark}
                        alt={APP_NAME}
                        className="h-7 w-auto"
                    />
                    <button
                        type="button"
                        onClick={onMobileClose}
                        aria-label="Close menu"
                        className="rounded-lg p-1.5 text-muted hover:bg-white/70 hover:text-ink"
                    >
                        <X className="size-5" aria-hidden />
                    </button>
                </div>
                {nav(false)}
            </aside>
        </>
    );
}
