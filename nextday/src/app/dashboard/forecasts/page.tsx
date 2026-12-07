import { requireUser } from "@server/services/auth.service";
import { listDatasets } from "@server/services/dataset.service";
import type { Metadata } from "next";
import { Suspense } from "react";
import { ForecastBoard } from "@/components/forecasts/forecast-board";
import { Card } from "@/components/ui/card";

export const metadata: Metadata = { title: "Forecasts" };

async function Forecasts() {
    const user = await requireUser();
    return <ForecastBoard initialDatasets={await listDatasets(user.id)} />;
}

export default function ForecastsPage() {
    return (
        <div className="pt-4">
            <Suspense fallback={<Card strong className="h-64 animate-pulse" />}>
                <Forecasts />
            </Suspense>
        </div>
    );
}
