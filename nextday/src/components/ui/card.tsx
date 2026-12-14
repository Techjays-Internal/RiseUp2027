import type { ComponentProps } from "react";
import { cn } from "@/lib/cn";

export function Card({
    className,
    strong,
    ...rest
}: ComponentProps<"div"> & { strong?: boolean }) {
    return (
        <div
            className={cn(
                strong ? "glass-strong" : "glass",
                "rounded-card",
                className,
            )}
            {...rest}
        />
    );
}
