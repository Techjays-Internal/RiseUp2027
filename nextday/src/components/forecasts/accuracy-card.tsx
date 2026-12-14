"use client";

import { Target } from "lucide-react";
import { useEffect, useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Card } from "@/components/ui/card";
import { api } from "@/lib/api-client";
import type { AccuracyView } from "@/lib/datasets";
import { formatQty } from "@/lib/format";

const DIRECTION = {
    over: { tone: "accent", label: "Ran high" },
    under: { tone: "accent", label: "Ran low" },
    "on target": { tone: "success", label: "On target" },
} as const;

export function AccuracyCard({ refreshKey }: { refreshKey: number }) {
    const [report, setReport] = useState<AccuracyView | null>(null);

    useEffect(() => {
        if (refreshKey < 0) return;
        let ignore = false;
        api<AccuracyView>("/api/forecasts/accuracy")
            .then((r) => {
                if (!ignore) setReport(r);
            })
            .catch(() => undefined);
        return () => {
            ignore = true;
        };
    }, [refreshKey]);

    if (!report) return null;
    return (
        <Card className="flex flex-col gap-3 p-5 lg:col-span-2">
            <div className="flex items-center gap-2">
                <Target className="size-4 text-primary" aria-hidden />
                <h2 className="font-semibold">How past forecasts did</h2>
            </div>
            {!report.compared_days ? (
                <p className="text-sm text-muted">
                    {report.pending
                        ? `${report.pending} forecast day(s) are waiting for actual sales. Upload a newer sales file that covers those days and each forecast is scored against what really sold.`
                        : "Forecasts you make here or in chat are saved. When you upload a newer sales file, each one is scored against what really sold."}
                </p>
            ) : (
                <>
                    {report.overall && (
                        <p className="text-sm text-ink-soft">
                            Across {report.compared_days} product-days,
                            forecasts were off by{" "}
                            <strong>{report.overall.error_pct ?? "–"}%</strong>,
                            actual sales fell inside the range{" "}
                            <strong>{report.overall.within_range_pct}%</strong>{" "}
                            of the time, and the "prepare" amount was enough on{" "}
                            <strong>{report.overall.enough_at_p70_pct}%</strong>{" "}
                            of days.
                        </p>
                    )}
                    <div className="overflow-x-auto">
                        <table className="w-full text-sm">
                            <thead>
                                <tr className="border-b border-line text-left text-xs text-muted">
                                    <th className="py-2 pr-3 font-medium">
                                        Product
                                    </th>
                                    <th className="px-3 py-2 text-right font-medium">
                                        Days checked
                                    </th>
                                    <th className="px-3 py-2 text-right font-medium">
                                        Error
                                    </th>
                                    <th className="px-3 py-2 text-right font-medium">
                                        Inside range
                                    </th>
                                    <th className="px-3 py-2 text-right font-medium">
                                        Prepare was enough
                                    </th>
                                    <th className="py-2 pl-3 text-right font-medium">
                                        Tendency
                                    </th>
                                </tr>
                            </thead>
                            <tbody>
                                {report.items.map((i) => (
                                    <tr
                                        key={i.item}
                                        className="border-b border-line/60 last:border-0"
                                    >
                                        <td className="py-2.5 pr-3 font-medium text-ink">
                                            {i.item}
                                        </td>
                                        <td className="px-3 py-2.5 text-right tabular-nums">
                                            {i.days}
                                        </td>
                                        <td className="px-3 py-2.5 text-right tabular-nums">
                                            {i.error_pct === null
                                                ? "–"
                                                : `${i.error_pct}%`}
                                        </td>
                                        <td className="px-3 py-2.5 text-right tabular-nums">
                                            {i.within_range_pct}%
                                        </td>
                                        <td className="px-3 py-2.5 text-right tabular-nums">
                                            {i.enough_at_p70_pct}%
                                        </td>
                                        <td className="py-2.5 pl-3 text-right">
                                            <Badge
                                                tone={
                                                    DIRECTION[i.direction].tone
                                                }
                                            >
                                                {DIRECTION[i.direction].label}
                                                {i.direction !== "on target" &&
                                                    ` by ${formatQty(Math.abs(i.bias))}/day`}
                                            </Badge>
                                        </td>
                                    </tr>
                                ))}
                            </tbody>
                        </table>
                    </div>
                </>
            )}
        </Card>
    );
}
