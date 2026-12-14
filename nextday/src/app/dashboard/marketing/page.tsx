import { requireUser } from "@server/services/auth.service";
import { listCampaigns } from "@server/services/campaign.service";
import { getInstagramStatus } from "@server/services/instagram.service";
import type { Metadata } from "next";
import { Suspense } from "react";
import { CampaignBoard } from "@/components/marketing/campaign-board";
import { InstagramConnect } from "@/components/marketing/instagram-connect";
import { MarketingSkeleton } from "@/components/marketing/marketing-skeleton";

export const metadata: Metadata = { title: "Marketing" };

async function Marketing() {
    const user = await requireUser();
    const [status, campaigns] = await Promise.all([
        getInstagramStatus(user.id),
        listCampaigns(user.id),
    ]);
    return (
        <div className="space-y-6">
            <InstagramConnect status={status} />
            <CampaignBoard initialCampaigns={campaigns} />
        </div>
    );
}

export default function MarketingPage() {
    return (
        <div className="pt-4">
            <Suspense fallback={<MarketingSkeleton />}>
                <Marketing />
            </Suspense>
        </div>
    );
}
