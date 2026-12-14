import type { ReactNode } from "react";
import { cn } from "@/lib/cn";

export type BadgeTone = "success" | "primary" | "accent" | "neutral";

const TONES: Record<BadgeTone, string> = {
    success: "bg-success-soft text-success-ink",
    primary: "bg-primary-soft text-primary-strong",
    accent: "bg-accent-soft text-accent-ink",
    neutral: "bg-surface-muted text-muted",
};

export function Badge({
    tone = "neutral",
    className,
    children,
}: {
    tone?: BadgeTone;
    className?: string;
    children: ReactNode;
}) {
    return (
        <span
            className={cn(
                "inline-flex items-center rounded-lg px-2.5 py-1 text-xs font-medium",
                TONES[tone],
                className,
            )}
        >
            {children}
        </span>
    );
}
