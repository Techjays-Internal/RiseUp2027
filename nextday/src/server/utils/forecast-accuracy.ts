import "server-only";
import { round } from "./sales-analysis";

export interface ForecastPoint {
    item: string;
    date: string;
    expected: number;
    low: number;
    high: number;
    p70: number;
    model: string;
}

export interface ItemAccuracy {
    item: string;
    days: number;
    error_pct: number | null;
    within_range_pct: number;
    enough_at_p70_pct: number;
    bias: number;
    direction: "over" | "under" | "on target";
}

export interface AccuracyReport {
    compared_days: number;
    pending: number;
    overall: Omit<ItemAccuracy, "item"> | null;
    items: ItemAccuracy[];
    recent: (ForecastPoint & { actual: number })[];
}

export const itemKey = (item: string) => item.trim().toLowerCase();

function summarise(
    rows: (ForecastPoint & { actual: number })[],
): Omit<ItemAccuracy, "item"> {
    const actualSum = rows.reduce((a, r) => a + r.actual, 0);
    const absError = rows.reduce(
        (a, r) => a + Math.abs(r.expected - r.actual),
        0,
    );
    const bias =
        rows.reduce((a, r) => a + (r.expected - r.actual), 0) / rows.length;
    const errorPct = actualSum ? round((absError / actualSum) * 100) : null;
    const tolerance = Math.max(0.5, (actualSum / rows.length) * 0.05);
    return {
        days: rows.length,
        error_pct: errorPct,
        within_range_pct: round(
            (rows.filter((r) => r.actual >= r.low && r.actual <= r.high)
                .length /
                rows.length) *
                100,
        ),
        enough_at_p70_pct: round(
            (rows.filter((r) => r.p70 >= r.actual).length / rows.length) * 100,
        ),
        bias: round(bias),
        direction:
            Math.abs(bias) <= tolerance
                ? "on target"
                : bias > 0
                  ? "over"
                  : "under",
    };
}

export function scoreForecasts(
    forecasts: ForecastPoint[],
    actual: (item: string, date: string) => number | undefined,
    recentLimit = 10,
): AccuracyReport {
    const compared: (ForecastPoint & { actual: number })[] = [];
    let pending = 0;
    for (const f of forecasts) {
        const value = actual(f.item, f.date);
        if (value === undefined) pending += 1;
        else compared.push({ ...f, actual: value });
    }
    const byItem = new Map<string, (ForecastPoint & { actual: number })[]>();
    for (const row of compared) {
        const list = byItem.get(row.item) ?? [];
        list.push(row);
        byItem.set(row.item, list);
    }
    return {
        compared_days: compared.length,
        pending,
        overall: compared.length ? summarise(compared) : null,
        items: [...byItem.entries()]
            .map(([item, rows]) => ({ item, ...summarise(rows) }))
            .sort((a, b) => b.days - a.days || a.item.localeCompare(b.item)),
        recent: [...compared]
            .sort((a, b) => b.date.localeCompare(a.date))
            .slice(0, recentLimit),
    };
}
