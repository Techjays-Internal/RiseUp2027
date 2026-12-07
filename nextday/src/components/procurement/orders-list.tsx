"use client";

import Link from "next/link";
import { useState } from "react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { api } from "@/lib/api-client";
import { errorToast } from "@/lib/error-toast";
import { formatMoney, formatQty, formatRelative } from "@/lib/format";
import type { OrderAction, OrderView } from "@/lib/procurement";
import { ROUTES } from "@/lib/routes";
import { OrderStatusBadge } from "./status-badges";

const ACTIONS: Record<
    OrderView["status"],
    { action: OrderAction; label: string }[]
> = {
    placed: [
        { action: "confirm", label: "Confirm" },
        { action: "reject", label: "Reject" },
    ],
    confirmed: [
        { action: "ship", label: "Mark shipped" },
        { action: "reject", label: "Reject" },
    ],
    shipped: [],
    rejected: [],
};

function OrderActions({
    order,
    onChange,
}: {
    order: OrderView;
    onChange: (order: OrderView) => void;
}) {
    const [busy, setBusy] = useState<OrderAction | null>(null);
    const run = async (action: OrderAction) => {
        if (
            action === "reject" &&
            !window.confirm(
                "Reject this order? The reserved stock is released.",
            )
        )
            return;
        setBusy(action);
        try {
            const { order: updated } = await api<{ order: OrderView }>(
                `/api/seller/orders/${order.id}/action`,
                {
                    body: { action },
                },
            );
            onChange(updated);
            toast.success(`Order ${updated.status}`);
        } catch (error) {
            errorToast(error, "Couldn't update the order");
        } finally {
            setBusy(null);
        }
    };
    return (
        <div className="flex gap-2">
            {ACTIONS[order.status].map(({ action, label }) => (
                <Button
                    key={action}
                    size="sm"
                    variant={action === "reject" ? "ghost" : "primary"}
                    loading={busy === action}
                    disabled={busy !== null}
                    onClick={() => run(action)}
                >
                    {label}
                </Button>
            ))}
        </div>
    );
}

export function OrdersList({
    orders,
    onChange,
    empty,
}: {
    orders: OrderView[];
    onChange?: (order: OrderView) => void;
    empty: string;
}) {
    if (!orders.length)
        return (
            <p className="px-1 py-6 text-center text-sm text-muted">{empty}</p>
        );
    return (
        <div className="space-y-3">
            {orders.map((order) => (
                <Card key={order.id} strong className="p-4">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                        <div>
                            <p className="text-sm font-semibold text-ink">
                                {order.viewer_role === "seller"
                                    ? order.buyer_name
                                    : order.seller_name}
                            </p>
                            <p className="text-xs text-muted">
                                {order.lines.length} item(s) ·{" "}
                                {formatRelative(order.created_at)}
                                {order.run_id &&
                                order.viewer_role === "buyer" ? (
                                    <>
                                        {" · "}
                                        <Link
                                            href={ROUTES.procurementRun(
                                                order.run_id,
                                            )}
                                            className="text-primary hover:underline"
                                        >
                                            View run
                                        </Link>
                                    </>
                                ) : null}
                            </p>
                        </div>
                        <div className="flex items-center gap-3">
                            <span className="text-sm font-semibold tabular-nums text-ink">
                                {formatMoney(order.total)}
                            </span>
                            <OrderStatusBadge status={order.status} />
                        </div>
                    </div>
                    <ul className="mt-3 divide-y divide-line text-xs">
                        {order.lines.map((l) => (
                            <li
                                key={l.catalog_item_id}
                                className="flex justify-between gap-3 py-1.5"
                            >
                                <span className="text-ink-soft">
                                    {l.product}
                                </span>
                                <span className="tabular-nums text-muted">
                                    {formatQty(l.quantity, l.unit)} ×{" "}
                                    {formatMoney(l.unit_price)} ={" "}
                                    <span className="text-ink">
                                        {formatMoney(l.line_total)}
                                    </span>
                                </span>
                            </li>
                        ))}
                    </ul>
                    {onChange &&
                    order.viewer_role === "seller" &&
                    ACTIONS[order.status].length ? (
                        <div className="mt-3 border-t border-line pt-3">
                            <OrderActions order={order} onChange={onChange} />
                        </div>
                    ) : null}
                </Card>
            ))}
        </div>
    );
}
