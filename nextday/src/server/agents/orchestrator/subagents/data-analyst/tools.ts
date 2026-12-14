import "server-only";
import { MAX_CODE_CHARS } from "@server/integrations/sandbox/docker";
import { MAX_RANGE_HORIZON_DAYS } from "@server/services/forecast.service";
import {
    addDays,
    daysBetween,
    FIELDS,
    GROUP_BY,
    hasWaste,
    lastDate,
    METRICS,
    profile,
    query,
    round,
    trends,
    waste,
} from "@server/utils/sales-analysis";
import { frameToCsv, weekday } from "@server/utils/sales-table";
import { tool } from "@strands-agents/sdk";
import { z } from "zod";
import { type AnalystContext, type AnalystFile, NO_FILES } from "./context";

export const MAX_FORECAST_DAYS = 31;
const MAX_DAILY_ROWS = 150;
const STALE_AFTER_DAYS = 7;
const DAY_NAMES = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
const FULL_DAY_NAMES = [
    "Sunday",
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
];
const ISO_DATE = /^\d{4}-\d{2}-\d{2}$/;

const fileField = z
    .string()
    .optional()
    .describe(
        "Name of the attached file to use; omit when only one file is attached",
    );
const dateField = (text: string) =>
    z.string().regex(ISO_DATE, "Use YYYY-MM-DD").optional().describe(text);

function guarded<T>(
    ctx: AnalystContext,
    run: (f: AnalystFile, input: T) => object,
) {
    return (input: T & { file?: string }) => {
        try {
            const f = ctx.resolve(input.file);
            return ctx.note({ file: f.name, ...run(f, input) });
        } catch (error) {
            return { error: (error as Error).message };
        }
    };
}

export function analystTools(ctx: AnalystContext) {
    const anyWaste = [...ctx.files.values()].some((f) => hasWaste(f.frame));

    const datasetOverview = tool({
        name: "dataset_overview",
        description:
            "Products, units, date range and daily min/mean/max per product for one attached file.",
        inputSchema: z.object({ file: fileField }),
        callback: guarded(ctx, (f) => profile(f.frame)),
    });

    const querySales = tool({
        name: "query_sales",
        description:
            "Aggregate sold or wasted quantities in one attached file, filtered by product and date range, grouped by day, week, month, weekday or item.",
        inputSchema: z.object({
            file: fileField,
            item: z
                .string()
                .optional()
                .describe("Product name; omit for all products"),
            start_date: dateField("Inclusive start, YYYY-MM-DD"),
            end_date: dateField("Inclusive end, YYYY-MM-DD"),
            group_by: z
                .enum(GROUP_BY)
                .default("item")
                .describe("How to group rows"),
            metric: z
                .enum(METRICS)
                .default("sum")
                .describe("Aggregation per group"),
            field: z
                .enum(FIELDS)
                .default("sold")
                .describe("Quantity sold, or quantity wasted"),
        }),
        callback: guarded(ctx, (f, q: Parameters<typeof query>[1]) =>
            query(f.frame, q),
        ),
    });

    const recentTrends = tool({
        name: "recent_trends",
        description:
            "Per product in one file: last 7 days vs the previous 7 days, and the average by weekday.",
        inputSchema: z.object({ file: fileField }),
        callback: guarded(ctx, (f) => trends(f.frame)),
    });

    const wasteReport = tool({
        name: "waste_report",
        description:
            "Waste per product over the last 28 days for one file (if it has waste data).",
        inputSchema: z.object({ file: fileField }),
        callback: guarded(ctx, (f) => waste(f.frame)),
    });

    const forecast = tool({
        name: "forecast",
        description:
            "Forecast FUTURE demand with the TimesFM forecasting model for one attached file: chosen products (or all) for one day or a date range (max 31 days, only days after the file's last date). Returns expected (median), low-high (80% range) and p70 per product, daily values for ranges, and totals.",
        inputSchema: z.object({
            file: fileField,
            items: z
                .array(z.string())
                .optional()
                .describe("Product names to forecast; omit for all products"),
            start_date: dateField(
                "First day to forecast, YYYY-MM-DD; omit for tomorrow",
            ),
            end_date: dateField(
                "Last day to forecast, YYYY-MM-DD; omit for a single day",
            ),
        }),
        callback: async ({ file, items, start_date, end_date }) => {
            let f: AnalystFile;
            try {
                f = ctx.resolve(file);
            } catch (error) {
                return { error: (error as Error).message };
            }
            const known = f.frame.series.map((s) => s.item);
            const chosen: string[] = [];
            for (const q of items ?? []) {
                const key = q.trim().toLowerCase();
                const exact = known.filter((k) => k.toLowerCase() === key);
                const hits = exact.length
                    ? exact
                    : known.filter((k) => k.toLowerCase().includes(key));
                if (!hits.length)
                    return {
                        error: `No product like '${q}' in ${f.name}. Products: ${known.join(", ")}`,
                    };
                for (const h of hits) if (!chosen.includes(h)) chosen.push(h);
            }
            const selected = chosen.length ? chosen : known;
            const last = lastDate(f.frame);
            const today = ctx.ports.today();
            const tomorrow = addDays(today, 1);
            const afterData = addDays(last, 1);
            const start =
                start_date ?? [tomorrow, afterData].sort().at(-1) ?? afterData;
            const end = end_date ?? start;
            if (end < start) return { error: "end_date is before start_date." };
            if (start <= last) {
                return {
                    error: `${f.name} already has actual sales up to ${last}; use query_sales for those days and forecast only days after it.`,
                };
            }
            const days = daysBetween(start, end) + 1;
            if (days > MAX_FORECAST_DAYS)
                return {
                    error: `Forecast at most ${MAX_FORECAST_DAYS} days at a time; narrow the range.`,
                };
            if (daysBetween(last, end) > MAX_RANGE_HORIZON_DAYS) {
                return {
                    error: `The data ends ${last}; it can't forecast more than ${MAX_RANGE_HORIZON_DAYS} days beyond it. Ask the owner for newer data.`,
                };
            }
            const result = await ctx.ports.forecast(
                f.frame,
                selected,
                start,
                end,
            );
            await ctx.ports.recordForecast(f, result);
            ctx.forecasts.push({
                file: f.name,
                model: result.model,
                items: Object.keys(result.days),
            });
            const unitOf = new Map(f.frame.series.map((s) => [s.item, s.unit]));
            const products = Object.entries(result.days)
                .map(([item, rows]) => ({
                    item,
                    unit: unitOf.get(item),
                    total_expected: round(
                        rows.reduce((a, r) => a + r.expected, 0),
                    ),
                    total_p70: round(rows.reduce((a, r) => a + r.p70, 0)),
                    ...(days === 1 && rows[0]
                        ? {
                              expected: rows[0].expected,
                              low: rows[0].low,
                              high: rows[0].high,
                              p70: rows[0].p70,
                          }
                        : {}),
                }))
                .sort((a, b) => b.total_expected - a.total_expected);
            const dayName = (d: string) => FULL_DAY_NAMES[weekday(d)];
            const rowCount = days * products.length;
            return ctx.note({
                file: f.name,
                model: result.model,
                fallback_reason: result.fallbackReason,
                today,
                last_date_in_data: last,
                data_is_stale: daysBetween(last, today) > STALE_AFTER_DAYS,
                window: {
                    start: `${start} (${dayName(start)})`,
                    end: `${end} (${dayName(end)})`,
                    days,
                },
                products,
                ...(days > 1
                    ? {
                          daily:
                              rowCount <= MAX_DAILY_ROWS
                                  ? Object.fromEntries(
                                        Object.entries(result.days).map(
                                            ([item, rows]) => [
                                                item,
                                                rows.map((r) => ({
                                                    ...r,
                                                    weekday:
                                                        DAY_NAMES[
                                                            weekday(r.date)
                                                        ],
                                                })),
                                            ],
                                        ),
                                    )
                                  : "omitted (too many rows): call again with fewer products for day-by-day numbers",
                      }
                    : {}),
                notes: "expected = median; low-high = 80% range; p70 = a sensible 'prepare this much' level. Totals are sums of daily values.",
            });
        },
    });

    const runPython = tool({
        name: "run_python",
        description: `Run pandas/numpy/matplotlib code on ALL attached files in an isolated sandbox (no network, no disk, 20s limit). \`dfs\` = {file name: DataFrame}; \`df\` = the first file. Columns: date (datetime64), item (str), quantity (float, units sold)${anyWaste ? ", wasted (float) where available" : ""}. One row per product per day; missing days are 0. pd, np, plt (house style preset), BRAND, PALETTE and legend_top(ax) are ready. print() or set \`result\`; any open matplotlib figure is shown to the owner as a chart. Use for charts, cross-file comparisons and anything the other tools can't express.`,
        inputSchema: z.object({
            code: z
                .string()
                .min(1)
                .max(MAX_CODE_CHARS)
                .describe(
                    "Python code. print() what you need or assign the answer to `result`.",
                ),
        }),
        callback: async ({ code }) => {
            if (!ctx.files.size) return { ok: false, error: NO_FILES };
            const files = Object.fromEntries(
                [...ctx.files.values()].map((f) => [
                    f.name,
                    frameToCsv(f.frame),
                ]),
            );
            const res = await ctx.ports.runPython(code, files);
            if (!ctx.code.includes(code)) ctx.code.push(code);
            const charts = [];
            for (const image of res.images.slice(0, 4)) {
                charts.push(
                    await ctx.ports.saveChart(Buffer.from(image, "base64")),
                );
            }
            ctx.chartIds.push(...charts);
            return ctx.note({
                ok: res.ok,
                stdout: res.stdout,
                result: res.result,
                error: res.error,
                ...(charts.length
                    ? {
                          charts: `${charts.length} chart(s) rendered: the owner sees them under the reply.`,
                      }
                    : {}),
            });
        },
    });

    const forecastAccuracy = tool({
        name: "forecast_accuracy",
        description:
            "How accurate past forecasts were, once actual sales arrived in a newer file: per product, the error %, how often actual sales fell inside the forecast range, how often the p70 amount was enough, and whether forecasts ran over or under.",
        inputSchema: z.object({}),
        callback: async () => {
            const report = await ctx.ports.accuracy();
            return ctx.note(
                report.compared_days
                    ? report
                    : {
                          ...report,
                          note: "No past forecast can be checked yet: actual sales for forecast days arrive when the owner uploads a newer file.",
                      },
            );
        },
    });

    return [
        datasetOverview,
        querySales,
        recentTrends,
        wasteReport,
        forecast,
        forecastAccuracy,
        runPython,
    ];
}
