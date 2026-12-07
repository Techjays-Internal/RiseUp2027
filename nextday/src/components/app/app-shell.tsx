"use client";

import { Menu } from "lucide-react";
import { usePathname } from "next/navigation";
import { type ReactNode, useEffect, useState } from "react";
import { APP_NAV } from "@/lib/nav";
import { ROUTES } from "@/lib/routes";
import { ChatLink } from "./chat-link";
import { NotificationsMenu } from "./notifications-menu";
import { Sidebar } from "./sidebar";

const STORAGE_KEY = "nd:sidebar-collapsed";

export function AppShell({
    account,
    children,
}: {
    account: ReactNode;
    children: ReactNode;
}) {
    const pathname = usePathname();
    const [collapsed, setCollapsed] = useState(false);
    const [mobileOpen, setMobileOpen] = useState(false);

    useEffect(() => {
        setCollapsed(localStorage.getItem(STORAGE_KEY) === "1");
    }, []);
    const toggle = () =>
        setCollapsed((c) => {
            localStorage.setItem(STORAGE_KEY, c ? "0" : "1");
            return !c;
        });

    const title = pathname.startsWith(ROUTES.chat)
        ? "Chat"
        : (APP_NAV.find((n) =>
              n.href === ROUTES.dashboard
                  ? pathname === n.href
                  : pathname.startsWith(n.href),
          )?.label ?? "Overview");

    return (
        <div className="flex min-h-dvh gap-4 p-4">
            <Sidebar
                collapsed={collapsed}
                onToggle={toggle}
                mobileOpen={mobileOpen}
                onMobileClose={() => setMobileOpen(false)}
            />
            <div className="flex min-w-0 flex-1 flex-col gap-4">
                <div className="sticky top-0 z-30 -mt-4 bg-canvas pt-4">
                    <header className="flex h-16 items-center justify-between gap-3 rounded-2xl border border-line bg-surface pr-2.5 pl-3 shadow-lg shadow-primary/10 lg:pl-5">
                        <div className="flex items-center gap-2">
                            <button
                                type="button"
                                onClick={() => setMobileOpen(true)}
                                aria-label="Open menu"
                                className="grid size-10 place-items-center rounded-xl text-ink-soft hover:bg-white/70 lg:hidden"
                            >
                                <Menu className="size-5" aria-hidden />
                            </button>
                            <p className="text-lg font-semibold tracking-tight">
                                {title}
                            </p>
                        </div>
                        <div className="flex items-center gap-1">
                            <ChatLink />
                            <NotificationsMenu />
                            <span
                                className="mx-1 h-6 w-px bg-line-strong/70"
                                aria-hidden
                            />
                            {account}
                        </div>
                    </header>
                </div>
                <main className="flex-1 px-1 pb-6 lg:px-2">{children}</main>
            </div>
        </div>
    );
}
