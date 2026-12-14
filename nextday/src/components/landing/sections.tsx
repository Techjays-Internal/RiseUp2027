import {
    ArrowRight,
    ChartLine,
    FileSpreadsheet,
    MessagesSquare,
    ShieldCheck,
    ShoppingCart,
    Sparkles,
    UserRound,
    Wand2,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { LinkButton } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Logo } from "@/components/ui/logo";
import { ROUTES } from "@/lib/routes";

export function Hero() {
    return (
        <section
            id="product"
            className="mx-auto max-w-6xl scroll-mt-28 px-4 pt-14 sm:px-6 sm:pt-20"
        >
            <div className="mx-auto max-w-3xl text-center">
                <Badge tone="primary" className="gap-1.5 rounded-full px-3">
                    <Sparkles className="size-3.5" aria-hidden /> AI agents for
                    small businesses
                </Badge>
                <h1 className="mt-5 text-4xl font-semibold tracking-tight text-balance sm:text-6xl">
                    Know what your business needs{" "}
                    <span className="text-accent">tomorrow</span>
                </h1>
                <p className="mx-auto mt-5 max-w-2xl text-lg text-pretty text-muted">
                    Upload your sales history. Nextday's agents forecast
                    tomorrow for every product, answer questions in plain words,
                    and buy your supplies from other businesses at the lowest
                    price.
                </p>
                <div className="mt-8 flex flex-wrap items-center justify-center gap-3">
                    <LinkButton href={ROUTES.signup} size="lg" icon={null}>
                        Start free <ArrowRight className="size-4" aria-hidden />
                    </LinkButton>
                    <LinkButton href="#agents" size="lg" variant="secondary">
                        Meet the agents
                    </LinkButton>
                </div>
                <p className="mt-4 text-xs text-faint">
                    Cafés, grocers, bakeries, pharmacies, restaurants and shops.
                </p>
            </div>
        </section>
    );
}

const AGENTS = [
    {
        icon: UserRound,
        name: "Onboarding",
        text: "A two-minute chat learns your business: products, units, hours and what perishes.",
    },
    {
        icon: Wand2,
        name: "Data Cleaner",
        text: "Fixes messy CSV and Excel files in a locked-down sandbox and reports every change.",
    },
    {
        icon: ChartLine,
        name: "Demand Planner",
        text: "Forecasts tomorrow per product with Google TimesFM and tells you how much to prepare.",
    },
    {
        icon: MessagesSquare,
        name: "Chat assistant",
        text: "Ask anything about your sales. Get answers, forecasts and charts drawn from your own data.",
    },
    {
        icon: ShoppingCart,
        name: "Procurement swarm",
        text: "One buyer agent per seller, in parallel. Code, not the model, picks the cheapest mix.",
    },
];

export function Agents() {
    return (
        <section
            id="agents"
            className="mx-auto max-w-6xl scroll-mt-28 px-4 pt-28 sm:px-6"
        >
            <div className="max-w-2xl">
                <p className="text-sm font-medium text-primary">
                    Five agents, one tomorrow
                </p>
                <h2 className="mt-2 text-3xl font-semibold tracking-tight sm:text-4xl">
                    Each agent does one job well
                </h2>
                <p className="mt-3 text-muted">
                    They share what they learn about your business, so every
                    answer and plan is tailored to you.
                </p>
            </div>
            <div className="mt-10 grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
                {AGENTS.map(({ icon: Icon, name, text }) => (
                    <Card key={name} className="flex flex-col p-5">
                        <span className="grid size-11 place-items-center rounded-2xl bg-primary-soft text-primary-strong">
                            <Icon className="size-5" aria-hidden />
                        </span>
                        <h3 className="mt-5 font-semibold">{name}</h3>
                        <p className="mt-1.5 text-sm text-muted">{text}</p>
                    </Card>
                ))}
            </div>
        </section>
    );
}

const POINTS = [
    {
        title: "A range, not a guess",
        text: "Every forecast comes with a likely low and high, and a prepare-this-much level.",
    },
    {
        title: "Real dates",
        text: "Tomorrow, this weekend or next week are worked out from your calendar, never invented.",
    },
    {
        title: "Explained",
        text: "Each recommendation says why: weekday patterns, recent trends and waste.",
    },
];

export function Forecasting() {
    return (
        <section
            id="forecasting"
            className="mx-auto max-w-6xl scroll-mt-28 px-4 pt-28 sm:px-6"
        >
            <div className="grid items-center gap-10 lg:grid-cols-2">
                <div>
                    <p className="text-sm font-medium text-primary">
                        Forecasting
                    </p>
                    <h2 className="mt-2 text-3xl font-semibold tracking-tight sm:text-4xl">
                        Google TimesFM, tuned to your shop
                    </h2>
                    <ul className="mt-8 space-y-5">
                        {POINTS.map((p) => (
                            <li key={p.title} className="flex gap-4">
                                <span className="mt-0.5 grid size-8 shrink-0 place-items-center rounded-xl bg-success-soft text-success-ink">
                                    <ShieldCheck
                                        className="size-4"
                                        aria-hidden
                                    />
                                </span>
                                <div>
                                    <p className="font-medium">{p.title}</p>
                                    <p className="text-sm text-muted">
                                        {p.text}
                                    </p>
                                </div>
                            </li>
                        ))}
                    </ul>
                </div>
                <Card strong className="p-6">
                    <div className="flex items-center justify-between">
                        <p className="font-medium">
                            How much milk this weekend?
                        </p>
                        <Badge tone="primary">forecast</Badge>
                    </div>
                    <table className="mt-5 w-full text-sm">
                        <thead>
                            <tr className="text-left text-xs text-faint">
                                <th className="pb-2 font-normal">Day</th>
                                <th className="pb-2 font-normal">Expected</th>
                                <th className="pb-2 font-normal">Range</th>
                                <th className="pb-2 text-right font-normal">
                                    Prepare
                                </th>
                            </tr>
                        </thead>
                        <tbody>
                            {[
                                [
                                    "Sat 6 Dec",
                                    "31.7 L",
                                    "27.0 – 37.1",
                                    "33.7 L",
                                ],
                                [
                                    "Sun 7 Dec",
                                    "31.0 L",
                                    "26.4 – 36.1",
                                    "32.9 L",
                                ],
                            ].map(([day, exp, range, prep]) => (
                                <tr key={day} className="border-t border-line">
                                    <td className="py-3 font-medium">{day}</td>
                                    <td className="py-3">{exp}</td>
                                    <td className="py-3 text-muted">{range}</td>
                                    <td className="py-3 text-right">
                                        <span className="rounded-lg bg-accent-soft px-2 py-1 text-xs font-medium text-accent-ink">
                                            {prep}
                                        </span>
                                    </td>
                                </tr>
                            ))}
                        </tbody>
                    </table>
                    <p className="mt-4 text-xs text-faint">
                        Example answer from the Nextday chat assistant.
                    </p>
                </Card>
            </div>
        </section>
    );
}

const STEPS = [
    {
        icon: UserRound,
        title: "Tell it about your business",
        text: "Sign up and chat for two minutes.",
    },
    {
        icon: FileSpreadsheet,
        title: "Upload your sales",
        text: "Any CSV or Excel with dates and quantities.",
    },
    {
        icon: ChartLine,
        title: "Get tomorrow's plan",
        text: "Every evening, with reasons you can check.",
    },
];

export function HowItWorks() {
    return (
        <section className="mx-auto max-w-6xl px-4 pt-28 sm:px-6">
            <h2 className="text-center text-3xl font-semibold tracking-tight sm:text-4xl">
                Up and running in minutes
            </h2>
            <ol className="mt-10 grid gap-3 md:grid-cols-3">
                {STEPS.map(({ icon: Icon, title, text }, i) => (
                    <li key={title}>
                        <Card className="flex h-full items-start gap-4 p-5">
                            <span className="grid size-10 shrink-0 place-items-center rounded-2xl bg-primary text-gold">
                                <Icon className="size-5" aria-hidden />
                            </span>
                            <div>
                                <p className="text-xs font-medium text-faint">
                                    Step {i + 1}
                                </p>
                                <p className="font-semibold">{title}</p>
                                <p className="mt-1 text-sm text-muted">
                                    {text}
                                </p>
                            </div>
                        </Card>
                    </li>
                ))}
            </ol>
        </section>
    );
}

export function CallToAction() {
    return (
        <section className="mx-auto max-w-6xl px-4 pt-28 sm:px-6">
            <div className="relative overflow-hidden rounded-[28px] bg-primary px-6 py-14 text-center sm:px-12">
                <div className="pointer-events-none absolute -top-24 left-1/2 size-96 -translate-x-1/2 rounded-full bg-gold/30 blur-3xl" />
                <h2 className="relative text-3xl font-semibold tracking-tight text-gold sm:text-4xl">
                    Stop guessing tomorrow's order
                </h2>
                <p className="relative mx-auto mt-3 max-w-xl text-white/70">
                    Your first plan is ready as soon as your sales file is
                    uploaded.
                </p>
                <LinkButton
                    href={ROUTES.signup}
                    size="lg"
                    className="relative mt-8 bg-gold text-primary shadow-none hover:bg-gold-soft"
                >
                    Create your account{" "}
                    <ArrowRight className="size-4" aria-hidden />
                </LinkButton>
            </div>
        </section>
    );
}

export function SiteFooter() {
    return (
        <footer className="mx-auto mt-24 w-full max-w-6xl px-4 pb-10 sm:px-6">
            <div className="flex flex-col items-center justify-between gap-4 border-t border-line-strong/60 pt-8 sm:flex-row">
                <Logo />
                <p className="text-sm text-muted">
                    © 2026 Nextday. All rights reserved.
                </p>
            </div>
        </footer>
    );
}
