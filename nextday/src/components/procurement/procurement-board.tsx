"use client";

import { Play, ShoppingCart } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { api } from "@/lib/api-client";
import { cn } from "@/lib/cn";
import { errorToast } from "@/lib/error-toast";
import { formatMoney, formatQty, formatRelative } from "@/lib/format";
import type {
    OrderView,
    ProcurementRunListItem,
    PurchaseListView,
} from "@/lib/procurement";
import { ROUTES } from "@/lib/routes";
import { useLive } from "@/lib/use-live";
import { OrdersList } from "./orders-list";
import { RunStatusBadge } from "./status-badges";
import { UploadButton } from "./upload-button";

export function ProcurementBoard({
    initialLists,
    initialRuns,
    initialOrders,
}: {
    initialLists: PurchaseListView[];
    initialRuns: ProcurementRunListItem[];
    initialOrders: OrderView[];
}) {
    const router = useRouter();
    const [lists, setLists] = useState(initialLists);
    const [selectedId, setSelectedId] = useState(initialLists[0]?.id ?? null);
    const [runs, setRuns] = useState(initialRuns);
    const [orders, setOrders] = useState(initialOrders);
    const [starting, setStarting] = useState(false);
    const selected = lists.find((l) => l.id === selectedId) ?? null;

    useLive(async (event) => {
        if (event.type !== "procurement_event") return;
        if (
            !["run_completed", "run_failed", "order_status"].includes(
                event.event.type,
            )
        )
            return;
        try {
            const [r, o] = await Promise.all([
                api<{ runs: ProcurementRunListItem[] }>(
                    "/api/procurement/runs",
                ),
                api<{ orders: OrderView[] }>("/api/procurement/orders"),
            ]);
            setRuns(r.runs);
            setOrders(o.orders);
        } catch {}
    });

    const start = async () => {
        if (!selected) return;
        setStarting(true);
        try {
            const { run_id } = await api<{ run_id: string }>(
                "/api/procurement/runs",
                { body: { list_id: selected.id } },
            );
            toast.success("Procurement started");
            router.push(ROUTES.procurementRun(run_id));
        } catch (error) {
            errorToast(error, "Couldn't start procurement");
            setStarting(false);
        }
    };

    return (
        <div className="space-y-6">
            <Card strong className="space-y-4 p-5">
                <div className="flex flex-wrap items-start justify-between gap-3">
                    <div>
                        <h1 className="text-lg font-semibold text-ink">
                            Buy from the marketplace
                        </h1>
                        <p className="max-w-xl text-sm text-muted">
                            Upload a purchase list (CSV with item, quantity and
                            unit). A buyer agent asks every seller for a quote
                            at the same time, then the cheapest mix is ordered.
                        </p>
                    </div>
                    <UploadButton<{ list: PurchaseListView }>
                        path="/api/procurement/lists"
                        label="Upload list"
                        variant="secondary"
                        onUploaded={({ list }) => {
                            setLists((current) => [list, ...current]);
                            setSelectedId(list.id);
                            toast.success(
                                `${list.lines.length} item(s) read from ${list.filename}`,
                            );
                        }}
                    />
                </div>

                {lists.length ? (
                    <>
                        <div className="flex flex-wrap gap-2">
                            {lists.slice(0, 6).map((l) => (
                                <button
                                    key={l.id}
                                    type="button"
                                    onClick={() => setSelectedId(l.id)}
                                    className={cn(
                                        "rounded-xl border px-3 py-1.5 text-xs transition-colors",
                                        l.id === selectedId
                                            ? "border-primary bg-primary text-gold"
                                            : "border-line bg-white/70 text-ink-soft hover:bg-white",
                                    )}
                                >
                                    {l.filename} · {l.lines.length} items
                                </button>
                            ))}
                        </div>
                        {selected ? (
                            <div className="space-y-3">
                                <ul className="flex flex-wrap gap-2">
                                    {selected.lines.map((l) => (
                                        <li
                                            key={l.item}
                                            className="rounded-lg bg-surface-muted px-2.5 py-1 text-xs text-ink-soft"
                                        >
                                            {l.item} ·{" "}
                                            {formatQty(l.quantity, l.unit)}
                                        </li>
                                    ))}
                                </ul>
                                {selected.warnings.length ? (
                                    <ul className="rounded-2xl bg-accent-soft px-4 py-3 text-xs text-accent-ink">
                                        {selected.warnings.map((w) => (
                                            <li key={w}>{w}</li>
                                        ))}
                                    </ul>
                                ) : null}
                                <Button onClick={start} loading={starting}>
                                    <Play className="size-4" aria-hidden />
                                    Start procurement
                                </Button>
                            </div>
                        ) : null}
                    </>
                ) : (
                    <p className="flex items-center gap-2 text-sm text-muted">
                        <ShoppingCart className="size-4" aria-hidden />
                        No purchase lists yet.
                    </p>
                )}
            </Card>

            <section className="space-y-3">
                <h2 className="text-base font-semibold text-ink">Runs</h2>
                {runs.length ? (
                    <Card strong className="divide-y divide-line">
                        {runs.map((r) => (
                            <Link
                                key={r.id}
                                href={ROUTES.procurementRun(r.id)}
                                className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 transition-colors hover:bg-white/70"
                            >
                                <span>
                                    <span className="block text-sm font-medium text-ink">
                                        {r.list_filename}
                                    </span>
                                    <span className="block text-xs text-muted">
                                        {r.item_count} item(s) ·{" "}
                                        {formatRelative(r.created_at)}
                                    </span>
                                </span>
                                <span className="flex items-center gap-4 text-xs text-muted">
                                    {r.total !== null ? (
                                        <span className="tabular-nums text-ink">
                                            {formatMoney(r.total)}
                                        </span>
                                    ) : null}
                                    {r.savings ? (
                                        <span className="tabular-nums text-success-ink">
                                            saved {formatMoney(r.savings)}
                                        </span>
                                    ) : null}
                                    <RunStatusBadge status={r.status} />
                                </span>
                            </Link>
                        ))}
                    </Card>
                ) : (
                    <p className="text-sm text-muted">
                        No procurement runs yet.
                    </p>
                )}
            </section>

            <section className="space-y-3">
                <h2 className="text-base font-semibold text-ink">My orders</h2>
                <OrdersList
                    orders={orders}
                    empty="Orders placed by procurement appear here."
                />
            </section>
        </div>
    );
}
