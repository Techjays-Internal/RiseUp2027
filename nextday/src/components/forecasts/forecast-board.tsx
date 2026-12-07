"use client";

import {
    ChartLine,
    FileSpreadsheet,
    MessageSquare,
    RefreshCw,
    Trash2,
    TriangleAlert,
} from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { UploadButton } from "@/components/procurement/upload-button";
import { Badge } from "@/components/ui/badge";
import { Button, LinkButton } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { api } from "@/lib/api-client";
import { cn } from "@/lib/cn";
import type { DatasetForecastView, DatasetView } from "@/lib/datasets";
import { errorToast } from "@/lib/error-toast";
import { formatQty, formatRelative } from "@/lib/format";
import { ROUTES } from "@/lib/routes";
import { AccuracyCard } from "./accuracy-card";

const dayLabel = (iso: string) =>
    new Intl.DateTimeFormat("en-IN", {
        weekday: "long",
        day: "numeric",
        month: "short",
        timeZone: "UTC",
    }).format(new Date(`${iso}T00:00:00Z`));

function ForecastTable({ forecast }: { forecast: DatasetForecastView }) {
    return (
        <div className="overflow-x-auto">
            <table className="w-full text-sm">
                <thead>
                    <tr className="border-b border-line text-left text-xs text-muted">
                        <th className="py-2 pr-3 font-medium">Product</th>
                        <th className="px-3 py-2 text-right font-medium">
                            Expected
                        </th>
                        <th className="px-3 py-2 text-right font-medium">
                            Likely range
                        </th>
                        <th className="px-3 py-2 text-right font-medium">
                            Prepare
                        </th>
                        <th className="py-2 pl-3 text-right font-medium">
                            Last 7-day avg
                        </th>
                    </tr>
                </thead>
                <tbody>
                    {forecast.items.map((f) => (
                        <tr
                            key={f.item}
                            className="border-b border-line/60 last:border-0"
                        >
                            <td className="py-2.5 pr-3 font-medium text-ink">
                                {f.item}
                            </td>
                            <td className="px-3 py-2.5 text-right tabular-nums">
                                {formatQty(f.expected, f.unit)}
                            </td>
                            <td className="px-3 py-2.5 text-right text-muted tabular-nums">
                                {formatQty(f.low)}–{formatQty(f.high)}
                            </td>
                            <td className="px-3 py-2.5 text-right font-semibold text-primary tabular-nums">
                                {formatQty(f.p70, f.unit)}
                            </td>
                            <td className="py-2.5 pl-3 text-right text-muted tabular-nums">
                                {formatQty(f.last_7_day_avg)}
                            </td>
                        </tr>
                    ))}
                </tbody>
            </table>
        </div>
    );
}

export function ForecastBoard({
    initialDatasets,
}: {
    initialDatasets: DatasetView[];
}) {
    const [datasets, setDatasets] = useState(initialDatasets);
    const [selectedId, setSelectedId] = useState(
        initialDatasets[0]?.id ?? null,
    );
    const [forecast, setForecast] = useState<DatasetForecastView | null>(null);
    const [loading, setLoading] = useState(false);
    const [accuracyKey, setAccuracyKey] = useState(0);
    const selected = datasets.find((d) => d.id === selectedId) ?? null;

    const load = useCallback(async (id: string) => {
        setLoading(true);
        setForecast(null);
        try {
            setForecast(
                await api<DatasetForecastView>(`/api/datasets/${id}/forecast`),
            );
            setAccuracyKey((k) => k + 1);
        } catch (error) {
            errorToast(error, "Couldn't make the forecast");
        } finally {
            setLoading(false);
        }
    }, []);

    useEffect(() => {
        if (selectedId) load(selectedId);
    }, [selectedId, load]);

    const remove = async (d: DatasetView) => {
        if (
            !window.confirm(
                `Delete ${d.filename}? Chats it was attached to will no longer see it.`,
            )
        )
            return;
        try {
            await api(`/api/datasets/${d.id}`, { method: "DELETE" });
            const rest = datasets.filter((x) => x.id !== d.id);
            setDatasets(rest);
            if (selectedId === d.id) setSelectedId(rest[0]?.id ?? null);
            toast.success("Sales file deleted");
        } catch (error) {
            errorToast(error, "Couldn't delete the file");
        }
    };

    const upload = (
        <UploadButton<{ dataset: DatasetView }>
            path="/api/datasets"
            label="Upload sales file"
            onUploaded={({ dataset }) => {
                setDatasets((list) => [dataset, ...list]);
                setSelectedId(dataset.id);
                toast.success(`${dataset.filename} uploaded`);
            }}
        />
    );

    if (!datasets.length) {
        return (
            <Card
                strong
                className="flex flex-col items-center gap-3 px-6 py-16 text-center"
            >
                <span className="grid size-12 place-items-center rounded-2xl bg-gold-soft text-gold-ink">
                    <ChartLine className="size-6" aria-hidden />
                </span>
                <p className="text-lg font-semibold">No sales files yet</p>
                <p className="max-w-md text-sm text-muted">
                    Upload a CSV of your daily sales (date, item and quantity
                    sold; waste optional, at least 14 days). Tomorrow's demand
                    for every product appears here, and you can attach the file
                    in chat to ask questions, forecast any day and get charts.
                </p>
                {upload}
            </Card>
        );
    }

    return (
        <div className="grid gap-4 lg:grid-cols-[320px_1fr]">
            <Card className="flex flex-col gap-3 p-4">
                <div className="flex items-center justify-between gap-2">
                    <h2 className="font-semibold">Sales files</h2>
                    {upload}
                </div>
                <ul className="space-y-1.5">
                    {datasets.map((d) => (
                        <li key={d.id} className="group relative">
                            <button
                                type="button"
                                onClick={() => setSelectedId(d.id)}
                                className={cn(
                                    "flex w-full items-start gap-2.5 rounded-xl px-3 py-2.5 pr-10 text-left transition-colors hover:bg-white/80",
                                    d.id === selectedId && "bg-white shadow-sm",
                                )}
                            >
                                <FileSpreadsheet
                                    className="mt-0.5 size-4 shrink-0 text-primary"
                                    aria-hidden
                                />
                                <span className="min-w-0">
                                    <span className="block truncate text-sm font-medium">
                                        {d.filename}
                                    </span>
                                    <span className="block text-xs text-muted">
                                        {d.profile.start_date} →{" "}
                                        {d.profile.end_date} ·{" "}
                                        {d.profile.item_count} products
                                    </span>
                                    <span className="block text-[11px] text-faint">
                                        Uploaded {formatRelative(d.uploadedAt)}
                                    </span>
                                </span>
                            </button>
                            <button
                                type="button"
                                onClick={() => remove(d)}
                                aria-label={`Delete ${d.filename}`}
                                className="absolute top-2.5 right-2 grid size-7 place-items-center rounded-lg text-faint opacity-0 transition-opacity group-hover:opacity-100 hover:bg-surface-muted hover:text-ink focus-visible:opacity-100"
                            >
                                <Trash2 className="size-3.5" aria-hidden />
                            </button>
                        </li>
                    ))}
                </ul>
            </Card>

            <Card strong className="flex min-w-0 flex-col gap-4 p-5">
                {selected && (
                    <>
                        <div className="flex flex-wrap items-start justify-between gap-3">
                            <div className="min-w-0">
                                <p className="text-xs font-medium text-muted">
                                    Forecast for
                                </p>
                                <h2 className="text-lg font-semibold">
                                    {forecast
                                        ? dayLabel(forecast.targetDate)
                                        : "the next day"}
                                </h2>
                                <p className="truncate text-sm text-muted">
                                    {selected.filename} ·{" "}
                                    {selected.profile.days} days of history
                                </p>
                            </div>
                            <div className="flex items-center gap-2">
                                <Button
                                    variant="secondary"
                                    size="sm"
                                    onClick={() => load(selected.id)}
                                    loading={loading}
                                >
                                    <RefreshCw className="size-4" aria-hidden />
                                    Refresh
                                </Button>
                                <LinkButton
                                    href={ROUTES.chat}
                                    variant="dark"
                                    size="sm"
                                >
                                    <MessageSquare
                                        className="size-4"
                                        aria-hidden
                                    />
                                    Ask in chat
                                </LinkButton>
                            </div>
                        </div>
                        {forecast && (
                            <div className="flex flex-wrap gap-2">
                                <Badge
                                    tone={
                                        forecast.fallbackReason
                                            ? "accent"
                                            : "success"
                                    }
                                >
                                    Model: {forecast.model}
                                </Badge>
                                {forecast.stale && (
                                    <Badge tone="accent">
                                        Data ends {forecast.lastDateInData}
                                    </Badge>
                                )}
                            </div>
                        )}
                        {forecast?.fallbackReason && (
                            <p className="flex items-start gap-2 rounded-xl bg-accent-soft px-3 py-2 text-xs text-accent-ink">
                                <TriangleAlert
                                    className="mt-0.5 size-3.5 shrink-0"
                                    aria-hidden
                                />
                                The TimesFM forecasting service wasn't
                                available, so these numbers use the average of
                                the same weekday over the last 8 weeks.
                            </p>
                        )}
                        {selected.warnings.length > 0 && (
                            <ul className="space-y-1 text-xs text-muted">
                                {selected.warnings.map((w) => (
                                    <li key={w}>· {w}</li>
                                ))}
                            </ul>
                        )}
                        {loading && (
                            <div className="space-y-2">
                                {[0, 1, 2, 3, 4].map((n) => (
                                    <div
                                        key={n}
                                        className="h-9 animate-pulse rounded-lg bg-white/60"
                                    />
                                ))}
                            </div>
                        )}
                        {forecast && <ForecastTable forecast={forecast} />}
                        {forecast && (
                            <p className="text-xs text-faint">
                                Expected is the median forecast; the range
                                covers 80% of likely outcomes. "Prepare" is the
                                70th percentile: enough for most days without
                                much left over.
                            </p>
                        )}
                    </>
                )}
            </Card>
            <AccuracyCard refreshKey={accuracyKey} />
        </div>
    );
}
