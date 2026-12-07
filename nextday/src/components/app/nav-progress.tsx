"use client";

import { useLinkStatus } from "next/link";

export function NavProgress() {
    const { pending } = useLinkStatus();
    if (!pending) return null;
    return (
        <span
            role="progressbar"
            aria-label="Loading page"
            className="pointer-events-none fixed inset-x-0 top-0 z-[60] h-0.5 overflow-hidden bg-accent/20"
        >
            <span className="block h-full w-1/3 rounded-full bg-accent motion-safe:animate-[nd-indeterminate_1.1s_ease-in-out_infinite]" />
        </span>
    );
}
