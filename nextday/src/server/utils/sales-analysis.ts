import "server-only";
import type {
    DatasetProfile,
    ForecastDay,
    SalesFrame,
    SalesSeries,
} from "@/lib/datasets";
import { addDays, DataError, daysBetween, weekday } from "./sales-table";

export const WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
export const GROUP_BY = ["day", "week", "month", "weekday", "item"] as const;
export const METRICS = ["sum", "mean", "max", "min"] as const;
export const FIELDS = ["sold", "wasted"] as const;
const MAX_QUERY_ROWS = 120;

export const round = (x: number, digits = 1) => {
    const f = 10 ** digits;
    return Math.round(x * f) / f;
};
const sum = (xs: number[]) => xs.reduce((a, b) => a + b, 0);
const mean = (xs: number[]) => (xs.length ? sum(xs) / xs.length : 0);
const mondayIndex = (iso: string) => (weekday(iso) + 6) % 7;

function aggregate(values: number[], metric: (typeof METRICS)[number]) {
    if (!values.length) return 0;
    if (metric === "sum") return sum(values);
    if (metric === "mean") return mean(values);
    return metric === "max" ? Math.max(...values) : Math.min(...values);
}

export function percentile(values: number[], p: number) {
    if (!values.length) return 0;
    const sorted = [...values].sort((a, b) => a - b);
    const rank = (p / 100) * (sorted.length - 1);
    const lo = Math.floor(rank);
    const hi = Math.ceil(rank);
    return sorted[lo] + (sorted[hi] - sorted[lo]) * (rank - lo);
}

export const lastDate = (frame: SalesFrame) =>
    frame.dates[frame.dates.length - 1];
export const hasWaste = (frame: SalesFrame) =>
    frame.series.some((s) => s.wasted);

export function resolveItem(frame: SalesFrame, name: string) {
    const key = name.trim().toLowerCase();
    const exact = frame.series.find((s) => s.item.toLowerCase() === key);
    if (exact) return exact.item;
    const partial = frame.series.filter((s) => {
        const item = s.item.toLowerCase();
        return item.includes(key) || key.includes(item);
    });
    return partial.length === 1 ? partial[0].item : null;
}

export function profile(frame: SalesFrame): DatasetProfile {
    const items = frame.series
        .map((s) => ({
            item: s.item,
            ...(s.unit ? { unit: s.unit } : {}),
            total: round(sum(s.sold)),
            daily_mean: round(mean(s.sold)),
            daily_min: round(Math.min(...s.sold)),
            daily_max: round(Math.max(...s.sold)),
            zero_days: s.sold.filter((v) => v === 0).length,
        }))
        .sort((a, b) => b.total - a.total);
    return {
        start_date: frame.dates[0],
        end_date: lastDate(frame),
        days: frame.dates.length,
        item_count: items.length,
        has_waste_data: hasWaste(frame),
        items,
    };
}

function weekdayAverages(frame: SalesFrame, values: number[]) {
    const buckets: number[][] = WEEKDAYS.map(() => []);
    frame.dates.forEach((d, i) => {
        buckets[mondayIndex(d)].push(values[i]);
    });
    return buckets.map((b) => (b.length ? mean(b) : null));
}

export function trends(frame: SalesFrame) {
    const n = frame.dates.length;
    const end = lastDate(frame);
    const target = addDays(end, 1);
    return {
        last_date: end,
        plan_date: target,
        plan_weekday: WEEKDAYS[mondayIndex(target)],
        items: frame.series.map((s) => {
            const a = mean(s.sold.slice(Math.max(0, n - 7)));
            const b = mean(
                s.sold.slice(Math.max(0, n - 14), Math.max(0, n - 7)),
            );
            const byWeekday = weekdayAverages(frame, s.sold);
            const known = byWeekday.flatMap((v, i) =>
                v === null ? [] : [{ i, v }],
            );
            const busiest = known.reduce((x, y) => (y.v > x.v ? y : x));
            const quietest = known.reduce((x, y) => (y.v < x.v ? y : x));
            const overall = mean(known.map((k) => k.v)) || 1;
            return {
                item: s.item,
                last_7_day_avg: round(a),
                previous_7_day_avg: round(b),
                change_pct: b ? round(((a - b) / b) * 100) : null,
                weekday_avg: Object.fromEntries(
                    known.map((k) => [WEEKDAYS[k.i], round(k.v)]),
                ),
                busiest_weekday: WEEKDAYS[busiest.i],
                quietest_weekday: WEEKDAYS[quietest.i],
                weekday_swing_pct: round(
                    ((busiest.v - quietest.v) / overall) * 100,
                ),
            };
        }),
    };
}

export function waste(frame: SalesFrame) {
    if (!hasWaste(frame))
        return {
            available: false,
            message: "The file has no wasted or leftover column.",
        };
    const start = Math.max(0, frame.dates.length - 28);
    const items = frame.series
        .map((s) => {
            const w = (s.wasted ?? []).slice(start);
            const made = sum(s.sold.slice(start)) + sum(w);
            return {
                item: s.item,
                wasted_last_28_days: round(sum(w)),
                avg_wasted_per_day: round(mean(w)),
                waste_rate_pct: made ? round((sum(w) / made) * 100) : 0,
                days_with_waste: w.filter((v) => v > 0).length,
            };
        })
        .sort((a, b) => b.waste_rate_pct - a.waste_rate_pct);
    return { available: true, window_days: 28, items };
}

export interface SalesQuery {
    item?: string;
    start_date?: string;
    end_date?: string;
    group_by: (typeof GROUP_BY)[number];
    metric: (typeof METRICS)[number];
    field: (typeof FIELDS)[number];
}

const weekStart = (iso: string) => addDays(iso, -mondayIndex(iso));

const GROUPERS: Record<
    Exclude<SalesQuery["group_by"], "item">,
    (iso: string) => string
> = {
    day: (d) => d,
    week: (d) => `week of ${weekStart(d)}`,
    month: (d) => d.slice(0, 7),
    weekday: (d) => WEEKDAYS[mondayIndex(d)],
};

export function query(frame: SalesFrame, q: SalesQuery) {
    if (q.field === "wasted" && !hasWaste(frame))
        throw new DataError("This file has no waste data.");
    let series: SalesSeries[] = frame.series;
    let itemLabel = "all items";
    if (q.item) {
        const resolved = resolveItem(frame, q.item);
        if (!resolved) {
            throw new DataError(
                `Unknown item '${q.item}'. Items: ${frame.series.map((s) => s.item).join(", ")}`,
            );
        }
        series = series.filter((s) => s.item === resolved);
        itemLabel = resolved;
    }
    const indexes = frame.dates.flatMap((d, i) =>
        (!q.start_date || d >= q.start_date) && (!q.end_date || d <= q.end_date)
            ? [i]
            : [],
    );
    if (!indexes.length)
        throw new DataError("No rows match that item and date range.");
    const values = (s: SalesSeries) =>
        q.field === "sold" ? s.sold : (s.wasted ?? []);

    let rows: { group: string; value: number }[];
    if (q.group_by === "item") {
        rows = series
            .map((s) => ({
                group: s.item,
                value: round(
                    aggregate(
                        indexes.map((i) => values(s)[i] ?? 0),
                        q.metric,
                    ),
                ),
            }))
            .sort((a, b) => b.value - a.value);
    } else {
        const grouper = GROUPERS[q.group_by];
        const groups = new Map<string, number[]>();
        for (const i of indexes) {
            const key = grouper(frame.dates[i]);
            const list = groups.get(key) ?? [];
            list.push(sum(series.map((s) => values(s)[i] ?? 0)));
            groups.set(key, list);
        }
        const keys =
            q.group_by === "weekday"
                ? WEEKDAYS.filter((d) => groups.has(d))
                : [...groups.keys()];
        rows = keys.map((k) => ({
            group: k,
            value: round(aggregate(groups.get(k) ?? [], q.metric)),
        }));
    }
    return {
        item: itemLabel,
        field: q.field,
        metric: q.metric,
        group_by: q.group_by,
        date_range: [
            frame.dates[indexes[0]],
            frame.dates[indexes[indexes.length - 1]],
        ],
        rows: rows.slice(0, MAX_QUERY_ROWS),
        truncated: rows.length > MAX_QUERY_ROWS,
        total: round(
            sum(indexes.map((i) => sum(series.map((s) => values(s)[i] ?? 0)))),
        ),
    };
}

export function cleanQuantiles(p: {
    low: number;
    expected: number;
    p70: number;
    high: number;
}) {
    const [low, expected, p70, high] = [p.low, p.expected, p.p70, p.high].map(
        (v) => Math.max(0, round(v)),
    );
    return {
        expected,
        low: Math.min(low, expected),
        high: Math.max(high, expected),
        p70: Math.max(p70, expected),
    };
}

export function baselineDay(
    frame: SalesFrame,
    s: SalesSeries,
    target: string,
): ForecastDay {
    const start = Math.max(0, frame.dates.length - 56);
    const recent = s.sold.slice(start);
    const sameWeekday = recent.filter(
        (_, i) => weekday(frame.dates[start + i]) === weekday(target),
    );
    const values = sameWeekday.length >= 3 ? sameWeekday : recent;
    return {
        date: target,
        ...cleanQuantiles({
            low: percentile(values, 10),
            expected: percentile(values, 50),
            p70: percentile(values, 70),
            high: percentile(values, 90),
        }),
    };
}

export function lastWeekAverage(s: SalesSeries) {
    return round(mean(s.sold.slice(-7)));
}

export { addDays, daysBetween };
