import { requireUser } from "@server/services/auth.service";
import {
    getCatalog,
    sellerOrders,
    sellerThreads,
} from "@server/services/marketplace.service";
import type { Metadata } from "next";
import { Suspense } from "react";
import { SellerBoard } from "@/components/procurement/seller-board";
import { Card } from "@/components/ui/card";

export const metadata: Metadata = { title: "Seller" };

async function Seller() {
    const user = await requireUser();
    const [catalog, orders, threads] = await Promise.all([
        getCatalog(user.id),
        sellerOrders(user.id),
        sellerThreads(user.id),
    ]);
    return (
        <SellerBoard
            initialCatalog={catalog}
            initialOrders={orders}
            initialThreads={threads}
        />
    );
}

export default function SellerPage() {
    return (
        <div className="pt-4">
            <Suspense fallback={<Card strong className="h-64 animate-pulse" />}>
                <Seller />
            </Suspense>
        </div>
    );
}
