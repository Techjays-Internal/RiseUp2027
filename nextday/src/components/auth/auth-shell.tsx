"use client";

import { ArrowLeft, CircleCheck, Droplet, Sparkles } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect } from "react";
import { AuthForm, type AuthMode } from "@/components/auth/auth-form";
import { Gauge, Wave } from "@/components/landing/mini-charts";
import { Badge } from "@/components/ui/badge";
import { Card } from "@/components/ui/card";
import { Logo } from "@/components/ui/logo";
import { cn } from "@/lib/cn";
import { APP_NAME, ROUTES } from "@/lib/routes";

const COPY: Record<
    AuthMode,
    {
        path: string;
        pageTitle: string;
        title: string;
        subtitle: string;
        badge: string;
        headline: string;
        points: string[];
    }
> = {
    "sign-in": {
        path: ROUTES.login,
        pageTitle: "Sign in",
        title: "Welcome back",
        subtitle: "Sign in to your Nextday account.",
        badge: "Your evening number-cruncher",
        headline: "So tomorrow's order is right.",
        points: [
            "Tomorrow's demand for every product",
            "Messy sales files cleaned automatically",
            "Answers and charts from your own data",
            "Supplies bought at the lowest price",
        ],
    },
    "sign-up": {
        path: ROUTES.signup,
        pageTitle: "Create account",
        title: "Create your account",
        subtitle: "Plan tomorrow's stock in minutes.",
        badge: "Set up in minutes",
        headline: "Start planning tomorrow, tonight.",
        points: [
            "Tell us about your business in a short chat",
            "Upload your sales file, in any format",
            "Get tomorrow's plan every evening",
            "Let agents buy your supplies",
        ],
    },
};

const SLIDE =
    "transition-transform duration-700 ease-[cubic-bezier(0.65,0,0.35,1)] motion-reduce:transition-none";
const FADE_IN = "motion-safe:animate-[nd-fade_450ms_ease-out_180ms_both]";

export function AuthShell() {
    const mode: AuthMode =
        usePathname() === ROUTES.signup ? "sign-up" : "sign-in";
    const copy = COPY[mode];
    const signUp = mode === "sign-up";

    useEffect(() => {
        document.title = `${copy.pageTitle} · ${APP_NAME}`;
    }, [copy.pageTitle]);

    const switchMode = (next: AuthMode) => {
        if (next !== mode) window.history.pushState(null, "", COPY[next].path);
    };

    return (
        <main className="flex flex-1 flex-col p-4 sm:p-6">
            <div>
                <Link
                    href={ROUTES.home}
                    className="inline-flex items-center gap-1.5 text-sm font-medium text-muted transition-colors hover:text-ink"
                >
                    <ArrowLeft className="size-4" aria-hidden /> Back to home
                </Link>
            </div>
            <div className="flex flex-1 items-center justify-center pt-4">
                <div className="glass relative w-full max-w-6xl rounded-[28px] p-3 lg:h-[660px]">
                    <Card
                        strong
                        className={cn(
                            "relative z-10 flex flex-col overflow-hidden p-6 sm:p-10 lg:absolute lg:inset-y-3 lg:left-3 lg:w-[calc(50%-1.125rem)]",
                            SLIDE,
                            signUp && "lg:translate-x-[calc(100%+0.75rem)]",
                        )}
                    >
                        <Logo />
                        <div
                            key={mode}
                            className={cn(
                                "my-auto w-full max-w-sm self-center py-10",
                                FADE_IN,
                            )}
                        >
                            <h1 className="text-3xl font-semibold tracking-tight">
                                {copy.title}
                            </h1>
                            <p className="mt-2 mb-8 text-sm text-muted">
                                {copy.subtitle}
                            </p>
                            <AuthForm mode={mode} onSwitchMode={switchMode} />
                        </div>
                        <p className="text-xs text-faint">© 2026 Nextday</p>
                    </Card>

                    <div
                        className={cn(
                            "hidden overflow-hidden rounded-card bg-gradient-to-br from-gold-soft via-white/60 to-accent-soft/80 p-8 lg:absolute lg:inset-y-3 lg:right-3 lg:flex lg:w-[calc(50%-1.125rem)] lg:flex-col",
                            SLIDE,
                            signUp && "lg:-translate-x-[calc(100%+0.75rem)]",
                        )}
                    >
                        <div key={mode} className={FADE_IN}>
                            <Badge
                                tone="primary"
                                className="gap-1.5 rounded-full bg-white/80 px-3"
                            >
                                <Sparkles className="size-3.5" aria-hidden />{" "}
                                {copy.badge}
                            </Badge>
                            <h2 className="mt-5 max-w-md text-3xl font-semibold tracking-tight">
                                {copy.headline}
                            </h2>
                            <ul className="mt-6 space-y-2.5">
                                {copy.points.map((p) => (
                                    <li
                                        key={p}
                                        className="flex items-center gap-2.5 text-sm text-ink-soft"
                                    >
                                        <CircleCheck
                                            className="size-4 text-accent"
                                            aria-hidden
                                        />{" "}
                                        {p}
                                    </li>
                                ))}
                            </ul>
                        </div>

                        <div className="mt-auto grid grid-cols-2 gap-3 pt-10">
                            <div className="relative overflow-hidden rounded-card bg-success-soft p-5 pt-9 text-center shadow-[var(--shadow-card)]">
                                <Wave />
                                <Droplet
                                    className="mx-auto size-6 text-success-ink"
                                    aria-hidden
                                />
                                <p className="mt-2 text-2xl font-semibold">
                                    31.7 L
                                </p>
                                <p className="text-xs text-success-ink">
                                    Milk tomorrow · range 27–37
                                </p>
                            </div>
                            <Card strong className="p-5">
                                <p className="text-sm font-medium">
                                    Prep level
                                </p>
                                <p className="text-xs text-muted">
                                    Tea, cups for Saturday
                                </p>
                                <div className="relative mt-2">
                                    <Gauge
                                        value={0.72}
                                        label="Tea prep level, 72% of range"
                                    />
                                    <p className="absolute inset-x-0 bottom-0 text-center text-2xl font-semibold">
                                        375
                                    </p>
                                </div>
                            </Card>
                        </div>
                        <p className="mt-3 text-xs text-muted">
                            Forecasts powered by Google TimesFM
                        </p>
                    </div>
                </div>
            </div>
        </main>
    );
}
