"use client";

import { MessageSquare } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { cn } from "@/lib/cn";
import { ROUTES } from "@/lib/routes";
import { NavProgress } from "./nav-progress";

export function ChatLink() {
    const active = usePathname().startsWith(ROUTES.chat);
    return (
        <Link
            href={ROUTES.chat}
            aria-label="Chat with the assistant"
            aria-current={active ? "page" : undefined}
            title="Chat"
            className={cn(
                "grid size-10 place-items-center rounded-xl text-ink-soft transition-colors hover:bg-white/70 hover:text-ink",
                active && "bg-white/80 text-ink",
            )}
        >
            <MessageSquare className="size-[18px]" aria-hidden />
            <NavProgress />
        </Link>
    );
}
