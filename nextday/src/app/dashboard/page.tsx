import { requireUser } from "@server/services/auth.service";
import { getOverview } from "@server/services/overview.service";
import type { Metadata } from "next";
import { Suspense } from "react";
import {
    AttentionList,
    BusinessCard,
    MemoryCard,
    OverviewHeader,
    RecentCampaigns,
    RecentChats,
    RecentRuns,
    StatTiles,
} from "@/components/dashboard/overview-sections";
import { Card } from "@/components/ui/card";

export const metadata: Metadata = { title: "Overview" };

async function Overview() {
    const user = await requireUser();
    const data = await getOverview(user.id);
    return (
        <div className="space-y-6">
            <OverviewHeader
                profile={data.profile}
                fallbackName={user.email.split("@")[0]}
            />
            <StatTiles stats={data.stats} />
            <div className="grid gap-6 lg:grid-cols-3">
                <div className="space-y-6 lg:col-span-2">
                    <AttentionList items={data.attention} />
                    <div className="grid gap-6 md:grid-cols-2">
                        <RecentRuns runs={data.runs} />
                        <RecentCampaigns campaigns={data.campaigns} />
                    </div>
                    <RecentChats chats={data.chats} />
                </div>
                <div className="space-y-6">
                    <BusinessCard
                        profile={data.profile}
                        stats={data.stats}
                        instagram={data.instagram}
                    />
                    <MemoryCard
                        memories={data.memories}
                        count={data.memoryCount}
                    />
                </div>
            </div>
        </div>
    );
}

function OverviewSkeleton() {
    return (
        <div className="space-y-6">
            <div className="space-y-3">
                <div className="h-4 w-48 animate-pulse rounded-lg bg-white/40" />
                <div className="h-9 w-72 animate-pulse rounded-xl bg-white/50" />
            </div>
            <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
                {["spent", "saved", "orders", "posts"].map((key) => (
                    <Card key={key} strong className="h-32 animate-pulse" />
                ))}
            </div>
            <div className="grid gap-6 lg:grid-cols-3">
                <Card strong className="h-72 animate-pulse lg:col-span-2" />
                <Card strong className="h-72 animate-pulse" />
            </div>
        </div>
    );
}

export default function DashboardPage() {
    return (
        <div className="pt-4">
            <Suspense fallback={<OverviewSkeleton />}>
                <Overview />
            </Suspense>
        </div>
    );
}
