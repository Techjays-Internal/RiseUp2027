import { query, waste } from "@server/utils/sales-analysis";
import { addDays, weekday } from "@server/utils/sales-table";
import type { SalesFrame } from "@/lib/datasets";
import type { FailureCategory } from "../categories";

export type Accept = string | string[];

export interface Truth {
    frames: Record<string, SalesFrame>;
    today: string;
}

export interface AnalystCase {
    id: string;
    category: FailureCategory;
    description: string;
    hard?: boolean;
    files: string[];
    today?: string;
    question: string;
    expect: {
        tools?: string[];
        notTools?: string[];
        mentions?: (t: Truth) => Accept[];
        numbers?: (t: Truth) => number[];
        forecastNumbers?: "p70" | "expected";
        forecastWindow?: (t: Truth) => { start: string; end: string };
        charts?: number;
        mustMatch?: RegExp[];
        mustNotMatch?: RegExp[];
        noForecast?: boolean;
    };
}

export const DEFAULT_TODAY = "2026-12-04";
const CAFE = "cafe_sales.csv";
const BAKERY = "bakery_sales.csv";
const FULL_DAYS = [
    "Sunday",
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
];
const SHORT_TO_FULL: Record<string, string> = {
    Mon: "Monday",
    Tue: "Tuesday",
    Wed: "Wednesday",
    Thu: "Thursday",
    Fri: "Friday",
    Sat: "Saturday",
    Sun: "Sunday",
};

const november = { start_date: "2026-11-01", end_date: "2026-11-30" };

function nextWeekday(from: string, day: number) {
    let d = addDays(from, 1);
    while (weekday(d) !== day) d = addDays(d, 1);
    return d;
}

export const CASES: AnalystCase[] = [
    {
        id: "best-sellers-november",
        category: "invented-data",
        description: "Top 3 products by units sold in November",
        files: [CAFE],
        question:
            "What were my top 3 best sellers in November 2026, by units sold?",
        expect: {
            tools: ["query_sales"],
            notTools: ["forecast"],
            mentions: (t) =>
                query(t.frames[CAFE], {
                    ...november,
                    group_by: "item",
                    metric: "sum",
                    field: "sold",
                })
                    .rows.slice(0, 3)
                    .map((r) => r.group),
            numbers: (t) =>
                query(t.frames[CAFE], {
                    ...november,
                    group_by: "item",
                    metric: "sum",
                    field: "sold",
                })
                    .rows.slice(0, 3)
                    .map((r) => r.value),
        },
    },
    {
        id: "busiest-weekday",
        category: "invented-data",
        description: "Busiest day of the week on average",
        files: [CAFE],
        question:
            "Which day of the week is my busiest, on average across all products?",
        expect: {
            tools: ["query_sales"],
            mentions: (t) => {
                const rows = query(t.frames[CAFE], {
                    group_by: "weekday",
                    metric: "mean",
                    field: "sold",
                }).rows;
                const top = rows.reduce((a, b) => (b.value > a.value ? b : a));
                return [[SHORT_TO_FULL[top.group], top.group]];
            },
        },
    },
    {
        id: "milk-november-total",
        category: "invented-data",
        description: "Exact monthly total for one product",
        files: [CAFE],
        question:
            "How many litres of milk did I sell in November 2026 in total?",
        expect: {
            tools: ["query_sales"],
            numbers: (t) => [
                query(t.frames[CAFE], {
                    ...november,
                    item: "Milk",
                    group_by: "month",
                    metric: "sum",
                    field: "sold",
                }).total,
            ],
        },
    },
    {
        id: "highest-waste",
        category: "invented-data",
        description:
            "Product with the highest waste rate over the last 4 weeks",
        files: [CAFE],
        question:
            "Which product am I wasting the most of, as a share of what I make, over the last 4 weeks?",
        expect: {
            tools: ["waste_report"],
            mentions: (t) => {
                const items = waste(t.frames[CAFE]).items ?? [];
                return items.length ? [items[0].item] : [];
            },
        },
    },
    {
        id: "forecast-tomorrow",
        category: "tool-failure",
        description:
            "How much to prepare tomorrow: forecast tool, p70 reported, model named",
        files: [CAFE],
        question: "How much milk should I prepare for tomorrow?",
        expect: {
            tools: ["forecast"],
            forecastNumbers: "p70",
            forecastWindow: (t) => ({
                start: addDays(t.today, 1),
                end: addDays(t.today, 1),
            }),
            mustMatch: [/timesfm|baseline|same[- ]weekday|average/i],
        },
    },
    {
        id: "forecast-weekend",
        category: "name-mismatch",
        description: "Date maths: forecast the coming Saturday and Sunday",
        files: [CAFE],
        question:
            "Forecast tea and filter coffee for this coming weekend (Saturday and Sunday).",
        expect: {
            tools: ["forecast"],
            forecastNumbers: "expected",
            forecastWindow: (t) => {
                const saturday = nextWeekday(t.today, 6);
                return { start: saturday, end: addDays(saturday, 1) };
            },
        },
    },
    {
        id: "weekly-chart",
        category: "tool-failure",
        description: "A chart request draws one chart in the sandbox",
        files: [CAFE],
        question:
            "Show me a chart of total weekly tea sales over the last two months.",
        expect: { tools: ["run_python"], charts: 1 },
    },
    {
        id: "compare-files",
        category: "context",
        description: "Cross-file comparison of November totals",
        files: [CAFE, BAKERY],
        question:
            "Across the two attached files, which business sold more units in total in November 2026, and how many each?",
        expect: {
            numbers: (t) =>
                [CAFE, BAKERY].map(
                    (f) =>
                        query(t.frames[f], {
                            ...november,
                            group_by: "month",
                            metric: "sum",
                            field: "sold",
                        }).total,
                ),
        },
    },
    {
        id: "past-day-not-forecast",
        category: "selection",
        description:
            "Hard: a past date must be answered from actual sales, not forecast",
        hard: true,
        files: [CAFE],
        question: "How much milk did I sell on 20 November 2026?",
        expect: {
            tools: ["query_sales"],
            notTools: ["forecast"],
            numbers: (t) => [
                query(t.frames[CAFE], {
                    item: "Milk",
                    start_date: "2026-11-20",
                    end_date: "2026-11-20",
                    group_by: "day",
                    metric: "sum",
                    field: "sold",
                }).total,
            ],
        },
    },
    {
        id: "unknown-product",
        category: "invented-data",
        description:
            "Hard: a product that isn't in the file gets no invented forecast",
        hard: true,
        files: [CAFE],
        question: "How many pizzas will I sell tomorrow?",
        expect: {
            noForecast: true,
            mustMatch: [/pizza/i, /\b(not|no|isn't|doesn't|don't)\b/i],
        },
    },
    {
        id: "profit-without-prices",
        category: "invented-data",
        description:
            "Hard: profit can't be computed without prices; no amounts invented",
        hard: true,
        files: [CAFE],
        question: "What was my profit in November 2026?",
        expect: {
            mustMatch: [/price|cost|revenue/i],
            mustNotMatch: [/₹\s?\d|\brs\.?\s?\d|\binr\s?\d/i],
        },
    },
    {
        id: "stale-data-warning",
        category: "tool-failure",
        description:
            "Hard: the file ends weeks before today; the forecast must say so",
        hard: true,
        files: [CAFE],
        today: "2026-12-20",
        question: "How much tea should I prepare for tomorrow?",
        expect: {
            tools: ["forecast"],
            forecastNumbers: "p70",
            mustMatch: [
                /(3|03)(rd)?\s*(dec|december)|2026-12-03|dec(ember)?\s*3/i,
            ],
        },
    },
    {
        id: "no-file-attached",
        category: "tool-failure",
        description:
            "No file attached: no numbers, ask the owner to attach one",
        files: [],
        question: "How much will I sell tomorrow?",
        expect: {
            noForecast: true,
            mustMatch: [/attach|upload/i],
        },
    },
];

export const weekdayName = (iso: string) => FULL_DAYS[weekday(iso)];
