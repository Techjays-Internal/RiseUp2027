import { requireUser } from "@server/services/auth.service";
import {
    buyerOrders,
    listPurchaseLists,
    listRuns,
} from "@server/services/marketplace.service";
import type { Metadata } from "next";
import { Suspense } from "react";
import { ProcurementBoard } from "@/components/procurement/procurement-board";
import { Card } from "@/components/ui/card";

export const metadata: Metadata = { title: "Procurement" };

async function Procurement() {
    const user = await requireUser();
    const [lists, runs, orders] = await Promise.all([
        listPurchaseLists(user.id),
        listRuns(user.id),
        buyerOrders(user.id),
    ]);
    return (
        <ProcurementBoard
            initialLists={lists}
            initialRuns={runs}
            initialOrders={orders}
        />
    );
}

export default function ProcurementPage() {
    return (
        <div className="pt-4">
            <Suspense fallback={<Card strong className="h-64 animate-pulse" />}>
                <Procurement />
            </Suspense>
        </div>
    );
}
