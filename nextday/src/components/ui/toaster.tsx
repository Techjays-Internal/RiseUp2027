"use client";

import {
    CircleAlert,
    CircleCheck,
    Info,
    Loader2,
    TriangleAlert,
} from "lucide-react";
import { Toaster as Sonner } from "sonner";

export function Toaster() {
    return (
        <Sonner
            position="top-center"
            duration={5000}
            visibleToasts={3}
            closeButton
            icons={{
                success: <CircleCheck className="size-4 text-success-ink" />,
                error: <CircleAlert className="size-4 text-rose-600" />,
                warning: <TriangleAlert className="size-4 text-accent" />,
                info: <Info className="size-4 text-primary" />,
                loading: <Loader2 className="size-4 animate-spin text-muted" />,
            }}
            toastOptions={{
                unstyled: true,
                classNames: {
                    toast: "glass-strong flex w-[356px] items-start gap-3 rounded-2xl px-4 py-3.5 text-sm text-ink font-sans",
                    icon: "mt-0.5 shrink-0",
                    content: "flex-1 space-y-0.5",
                    title: "font-medium",
                    description: "text-[13px] text-muted",
                    closeButton:
                        "!left-auto !right-1.5 !top-1.5 !translate-0 !border-0 !bg-transparent text-faint hover:text-ink",
                },
            }}
        />
    );
}
