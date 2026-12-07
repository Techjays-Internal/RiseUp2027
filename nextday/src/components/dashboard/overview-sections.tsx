import type { OverviewData } from "@server/services/overview.service";
import {
    ArrowRight,
    BadgeIndianRupee,
    Bell,
    Brain,
    Clock,
    MapPin,
    Megaphone,
    MessageSquare,
    type Package,
    PiggyBank,
    ShoppingCart,
    Store,
    Truck,
} from "lucide-react";
import Link from "next/link";
import type { ReactNode } from "react";
import { CampaignStatusBadge } from "@/components/marketing/campaign-status";
import { RunStatusBadge } from "@/components/procurement/status-badges";
import { Badge } from "@/components/ui/badge";
import { Card } from "@/components/ui/card";
import { cn } from "@/lib/cn";
import { formatMoney, formatRelative } from "@/lib/format";
import { ROUTES } from "@/lib/routes";

function greeting(now = new Date()) {
    const hour = Number(
        new Intl.DateTimeFormat("en-IN", {
            hour: "numeric",
            hour12: false,
            timeZone: "Asia/Kolkata",
        }).format(now),
    );
    return hour < 12
        ? "Good morning"
        : hour < 17
          ? "Good afternoon"
          : "Good evening";
}

export function OverviewHeader({
    profile,
    fallbackName,
}: {
    profile: OverviewData["profile"];
    fallbackName: string;
}) {
    const today = new Intl.DateTimeFormat("en-IN", {
        dateStyle: "full",
        timeZone: "Asia/Kolkata",
    }).format(new Date());
    const facts = [
        profile?.business_type
            ? { icon: Store, text: profile.business_type }
            : null,
        profile?.city ? { icon: MapPin, text: profile.city } : null,
        profile?.opening_hours
            ? { icon: Clock, text: profile.opening_hours }
            : null,
    ].filter((f) => f !== null);
    return (
        <div className="flex flex-wrap items-end justify-between gap-4">
            <div>
                <p className="text-sm text-muted">{today}</p>
                <h1 className="mt-1 text-3xl font-semibold tracking-tight">
                    {greeting()},{" "}
                    {profile?.owner_name?.split(" ")[0] ?? fallbackName}
                </h1>
                <p className="mt-1 text-ink-soft">
                    Here's how{" "}
                    <span className="font-medium text-ink">
                        {profile?.business_name ?? "your business"}
                    </span>{" "}
                    is doing.
                </p>
                {facts.length ? (
                    <ul className="mt-3 flex flex-wrap gap-2">
                        {facts.map(({ icon: Icon, text }) => (
                            <li
                                key={text}
                                className="inline-flex items-center gap-1.5 rounded-lg bg-white/70 px-2.5 py-1 text-xs text-ink-soft"
                            >
                                <Icon
                                    className="size-3.5 text-faint"
                                    aria-hidden
                                />
                                {text}
                            </li>
                        ))}
                    </ul>
                ) : null}
            </div>
            <Link
                href={ROUTES.chat}
                className="inline-flex h-10 items-center gap-2 rounded-xl bg-primary px-4 text-sm font-medium text-gold transition-colors hover:bg-primary-strong"
            >
                <MessageSquare className="size-4" aria-hidden />
                Ask the assistant
            </Link>
        </div>
    );
}

function Stat({
    icon: Icon,
    label,
    value,
    hint,
    href,
    highlight,
}: {
    icon: typeof Package;
    label: string;
    value: string;
    hint: string;
    href: string;
    highlight?: boolean;
}) {
    return (
        <Link href={href} className="group">
            <Card
                strong
                className="h-full p-5 transition-shadow group-hover:shadow-md"
            >
                <div className="flex items-center justify-between">
                    <p className="text-sm text-muted">{label}</p>
                    <span
                        className={cn(
                            "grid size-9 place-items-center rounded-xl",
                            highlight
                                ? "bg-success-soft text-success-ink"
                                : "bg-gold-soft text-gold-ink",
                        )}
                    >
                        <Icon className="size-4" aria-hidden />
                    </span>
                </div>
                <p className="mt-3 text-2xl font-semibold tabular-nums tracking-tight text-ink">
                    {value}
                </p>
                <p className="mt-1 text-xs text-muted">{hint}</p>
            </Card>
        </Link>
    );
}

export function StatTiles({ stats }: { stats: OverviewData["stats"] }) {
    return (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <Stat
                icon={BadgeIndianRupee}
                label="Spent through procurement"
                value={formatMoney(stats.spent)}
                hint={`${stats.completedRuns} completed run${stats.completedRuns === 1 ? "" : "s"}`}
                href={ROUTES.procurement}
            />
            <Stat
                icon={PiggyBank}
                label="Saved vs average quotes"
                value={formatMoney(stats.saved)}
                hint="Buying each item from the cheapest seller"
                href={ROUTES.procurement}
                highlight={stats.saved > 0}
            />
            <Stat
                icon={Truck}
                label="Orders on the way"
                value={String(stats.openOrders)}
                hint={
                    stats.openOrders
                        ? `${formatMoney(stats.openOrdersValue)} placed or confirmed`
                        : "Nothing pending"
                }
                href={ROUTES.procurement}
            />
            <Stat
                icon={Megaphone}
                label="Instagram posts"
                value={String(stats.postedCampaigns)}
                hint={
                    stats.liveCampaigns
                        ? `${stats.liveCampaigns} campaign(s) working now`
                        : "Posted by your marketing team"
                }
                href={ROUTES.marketing}
            />
        </div>
    );
}

export function Section({
    title,
    href,
    linkLabel,
    children,
    className,
}: {
    title: string;
    href?: string;
    linkLabel?: string;
    children: ReactNode;
    className?: string;
}) {
    return (
        <Card strong className={cn("flex flex-col p-5", className)}>
            <div className="mb-3 flex items-center justify-between gap-3">
                <h2 className="text-base font-semibold text-ink">{title}</h2>
                {href ? (
                    <Link
                        href={href}
                        className="inline-flex items-center gap-1 text-xs text-primary hover:underline"
                    >
                        {linkLabel ?? "View all"}
                        <ArrowRight className="size-3.5" aria-hidden />
                    </Link>
                ) : null}
            </div>
            {children}
        </Card>
    );
}

const Empty = ({ children }: { children: ReactNode }) => (
    <p className="py-6 text-center text-sm text-muted">{children}</p>
);

export function AttentionList({ items }: { items: OverviewData["attention"] }) {
    return (
        <Section title="Needs your attention">
            {items.length ? (
                <ul className="divide-y divide-line">
                    {items.map((item) => (
                        <li key={item.id}>
                            <Link
                                href={item.href}
                                className="flex items-center gap-3 rounded-xl px-2 py-3 transition-colors hover:bg-white/70"
                            >
                                <span
                                    className={cn(
                                        "grid size-9 shrink-0 place-items-center rounded-xl",
                                        item.tone === "accent"
                                            ? "bg-accent-soft text-accent-ink"
                                            : "bg-primary-tint text-primary",
                                    )}
                                >
                                    <Bell className="size-4" aria-hidden />
                                </span>
                                <span className="min-w-0 flex-1">
                                    <span className="block text-sm font-medium text-ink">
                                        {item.title}
                                    </span>
                                    <span className="block truncate text-xs text-muted">
                                        {item.text}
                                    </span>
                                </span>
                                <span className="shrink-0 text-xs font-medium text-primary">
                                    {item.action}
                                </span>
                            </Link>
                        </li>
                    ))}
                </ul>
            ) : (
                <Empty>You're all caught up.</Empty>
            )}
        </Section>
    );
}

export function RecentRuns({ runs }: { runs: OverviewData["runs"] }) {
    return (
        <Section title="Recent procurement" href={ROUTES.procurement}>
            {runs.length ? (
                <ul className="divide-y divide-line">
                    {runs.map((r) => (
                        <li key={r.id}>
                            <Link
                                href={ROUTES.procurementRun(r.id)}
                                className="flex items-center justify-between gap-3 rounded-xl px-2 py-2.5 hover:bg-white/70"
                            >
                                <span className="min-w-0">
                                    <span className="block truncate text-sm text-ink">
                                        {r.list_filename}
                                    </span>
                                    <span className="block text-xs text-muted">
                                        {r.item_count} items ·{" "}
                                        {formatRelative(r.created_at)}
                                        {r.total !== null
                                            ? ` · ${formatMoney(r.total)}`
                                            : ""}
                                    </span>
                                </span>
                                <RunStatusBadge status={r.status} />
                            </Link>
                        </li>
                    ))}
                </ul>
            ) : (
                <Empty>
                    No runs yet.{" "}
                    <Link
                        href={ROUTES.procurement}
                        className="text-primary hover:underline"
                    >
                        Upload a purchase list
                    </Link>
                </Empty>
            )}
        </Section>
    );
}

export function RecentCampaigns({
    campaigns,
}: {
    campaigns: OverviewData["campaigns"];
}) {
    return (
        <Section title="Marketing campaigns" href={ROUTES.marketing}>
            {campaigns.length ? (
                <ul className="divide-y divide-line">
                    {campaigns.map((c) => (
                        <li key={c.id}>
                            <Link
                                href={`${ROUTES.marketing}?campaign=${c.id}`}
                                className="flex items-center justify-between gap-3 rounded-xl px-2 py-2.5 hover:bg-white/70"
                            >
                                <span className="min-w-0">
                                    <span className="block truncate text-sm text-ink">
                                        {c.title}
                                    </span>
                                    <span className="block text-xs text-muted">
                                        {formatRelative(c.updatedAt)}
                                    </span>
                                </span>
                                <CampaignStatusBadge status={c.status} />
                            </Link>
                        </li>
                    ))}
                </ul>
            ) : (
                <Empty>
                    No campaigns yet. Ask the assistant for an Instagram post.
                </Empty>
            )}
        </Section>
    );
}

export function RecentChats({ chats }: { chats: OverviewData["chats"] }) {
    return (
        <Section
            title="Recent conversations"
            href={ROUTES.chat}
            linkLabel="New chat"
        >
            {chats.length ? (
                <ul className="divide-y divide-line">
                    {chats.map((c) => (
                        <li key={c.id}>
                            <Link
                                href={`${ROUTES.chat}?c=${c.id}`}
                                className="flex items-center gap-3 rounded-xl px-2 py-2.5 hover:bg-white/70"
                            >
                                <MessageSquare
                                    className="size-4 shrink-0 text-faint"
                                    aria-hidden
                                />
                                <span className="min-w-0 flex-1 truncate text-sm text-ink">
                                    {c.title}
                                </span>
                                <span className="shrink-0 text-xs text-muted">
                                    {formatRelative(c.updatedAt)}
                                </span>
                            </Link>
                        </li>
                    ))}
                </ul>
            ) : (
                <Empty>No conversations yet.</Empty>
            )}
        </Section>
    );
}

export function BusinessCard({
    profile,
    stats,
    instagram,
}: {
    profile: OverviewData["profile"];
    stats: OverviewData["stats"];
    instagram: OverviewData["instagram"];
}) {
    const items = profile?.items ?? [];
    return (
        <Section title="Your business">
            <dl className="grid grid-cols-2 gap-3 text-sm">
                <div className="rounded-xl bg-white/70 px-3 py-2">
                    <dt className="text-xs text-muted">Instagram</dt>
                    <dd className="mt-0.5 text-ink">
                        {instagram.state === "connected"
                            ? `@${instagram.accountName ?? "connected"}`
                            : "Not connected"}
                    </dd>
                </div>
                <div className="rounded-xl bg-white/70 px-3 py-2">
                    <dt className="text-xs text-muted">Seller catalog</dt>
                    <dd className="mt-0.5 text-ink">
                        <Link href={ROUTES.seller} className="hover:underline">
                            {stats.catalogItems
                                ? `${stats.catalogItems} products`
                                : "Not listed"}
                        </Link>
                    </dd>
                </div>
                <div className="rounded-xl bg-white/70 px-3 py-2">
                    <dt className="text-xs text-muted">Reply language</dt>
                    <dd className="mt-0.5 text-ink">
                        {profile?.preferred_language ?? "English"}
                    </dd>
                </div>
                <div className="rounded-xl bg-white/70 px-3 py-2">
                    <dt className="text-xs text-muted">Orders to confirm</dt>
                    <dd className="mt-0.5 text-ink">{stats.incomingOrders}</dd>
                </div>
            </dl>
            <p className="mt-4 mb-2 flex items-center gap-1.5 text-xs font-medium text-muted">
                <ShoppingCart className="size-3.5" aria-hidden />
                What you sell
            </p>
            {items.length ? (
                <ul className="flex flex-wrap gap-1.5">
                    {items.map((item) => (
                        <li key={item.name}>
                            <Badge
                                tone={item.perishable ? "accent" : "neutral"}
                            >
                                {item.name}
                                {item.unit ? (
                                    <span className="ml-1 opacity-70">
                                        · {item.unit}
                                    </span>
                                ) : null}
                            </Badge>
                        </li>
                    ))}
                </ul>
            ) : (
                <p className="text-sm text-muted">
                    Tell the assistant what you sell to personalise its advice.
                </p>
            )}
            {items.some((i) => i.perishable) ? (
                <p className="mt-2 text-[11px] text-faint">
                    Highlighted items are perishable.
                </p>
            ) : null}
            {profile?.notes ? (
                <p className="mt-3 text-sm text-ink-soft">{profile.notes}</p>
            ) : null}
        </Section>
    );
}

export function MemoryCard({
    memories,
    count,
}: {
    memories: OverviewData["memories"];
    count: number;
}) {
    return (
        <Section title="What the assistant remembers">
            {memories.length ? (
                <>
                    <ul className="space-y-2">
                        {memories.map((m) => (
                            <li
                                key={m.id}
                                className="flex items-start gap-2 text-sm"
                            >
                                <Brain
                                    className="mt-0.5 size-4 shrink-0 text-faint"
                                    aria-hidden
                                />
                                <span className="flex-1 text-ink-soft">
                                    {m.content}
                                </span>
                                <Badge className="shrink-0 capitalize">
                                    {m.category}
                                </Badge>
                            </li>
                        ))}
                    </ul>
                    {count > memories.length ? (
                        <p className="mt-3 text-xs text-muted">
                            Showing the latest {memories.length} of {count}.
                        </p>
                    ) : null}
                </>
            ) : (
                <Empty>
                    Nothing yet. Things you tell the assistant, like busy days
                    or supplier habits, are remembered automatically.
                </Empty>
            )}
        </Section>
    );
}
