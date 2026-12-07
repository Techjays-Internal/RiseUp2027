"use client";

import mark from "@public/logo-mark.png";
import Image from "next/image";
import { useEffect, useState } from "react";
import { cn } from "@/lib/cn";
import { APP_NAME } from "@/lib/routes";

const FAILSAFE_MS = 8000;
const FADE_MS = 300;

export function SplashScreen() {
    const [phase, setPhase] = useState<"visible" | "leaving" | "gone">(
        "visible",
    );

    useEffect(() => {
        let cancelled = false;
        const loaded =
            document.readyState === "complete"
                ? Promise.resolve()
                : new Promise<void>((resolve) =>
                      window.addEventListener("load", () => resolve(), {
                          once: true,
                      }),
                  );
        const failsafe = new Promise<void>((resolve) =>
            setTimeout(resolve, FAILSAFE_MS),
        );

        Promise.race([
            Promise.all([loaded, document.fonts?.ready]),
            failsafe,
        ]).then(() => {
            requestAnimationFrame(() =>
                requestAnimationFrame(() => {
                    if (cancelled) return;
                    setPhase("leaving");
                    setTimeout(() => !cancelled && setPhase("gone"), FADE_MS);
                }),
            );
        });
        return () => {
            cancelled = true;
        };
    }, []);

    if (phase === "gone") return null;

    return (
        <div
            id="nd-splash"
            role="status"
            aria-live="polite"
            className={cn(
                "fixed inset-0 z-[100] grid place-items-center bg-canvas transition-opacity duration-300",
                phase === "leaving" && "pointer-events-none opacity-0",
            )}
        >
            <div
                aria-hidden
                className="pointer-events-none absolute -top-48 -right-40 size-[44rem] rounded-full bg-gold/70 blur-[120px]"
            />
            <div className="relative flex flex-col items-center gap-6">
                <Image
                    src={mark}
                    alt=""
                    preload
                    className="size-16 rounded-[18px] shadow-[var(--shadow-float)] motion-safe:animate-[nd-breathe_1.6s_ease-in-out_infinite]"
                />
                <div
                    className="h-1 w-40 overflow-hidden rounded-full bg-line"
                    aria-hidden
                >
                    <div className="h-full w-1/3 rounded-full bg-accent motion-safe:animate-[nd-indeterminate_1.1s_ease-in-out_infinite]" />
                </div>
                <span className="sr-only">Loading {APP_NAME}…</span>
            </div>
            <noscript>
                <style>{"#nd-splash{display:none}"}</style>
            </noscript>
        </div>
    );
}
