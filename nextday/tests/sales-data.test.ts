import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, it } from "node:test";
import { AnalystContext, type AnalystPorts } from "@analyst/context";
import { analystTools } from "@analyst/tools";
import { baselineRange } from "@server/services/forecast.service";
import {
    baselineDay,
    percentile,
    profile,
    query,
    trends,
    waste,
} from "@server/utils/sales-analysis";
import {
    addDays,
    DataError,
    detectDateOrder,
    frameToCsv,
    normaliseSales,
    parseDate,
} from "@server/utils/sales-table";
import type { SalesFrame } from "@/lib/datasets";

const sample = (name: string) =>
    readFileSync(
        join(import.meta.dirname, "..", "sample_data", "sales", name),
        "utf8",
    );
const cafe = normaliseSales("cafe_sales.csv", sample("cafe_sales.csv"));

function wideCsv(days: number) {
    const lines = ["date,tea_cups,vadai"];
    for (let i = 0; i < days; i++)
        lines.push(
            `${addDays("2026-01-01", i)},${10 + i},${i % 7 === 5 ? 40 : 20}`,
        );
    return lines.join("\n");
}

function rawTotals(csv: string, item: string, from: string, to: string) {
    const [, ...rows] = csv.trim().split("\n");
    return rows
        .map((r) => r.split(","))
        .filter((c) => c[1] === item && c[0] >= from && c[0] <= to)
        .reduce((sum, c) => sum + Number(c[3]), 0);
}

const stubPorts = (overrides: Partial<AnalystPorts> = {}): AnalystPorts => ({
    forecast: async (frame, items, start, end) => ({
        model: "stub",
        fallbackReason: null,
        days: baselineRange(frame, items, start, end),
    }),
    runPython: async () => ({
        ok: true,
        stdout: "",
        result: "42",
        error: null,
        images: [],
        durationMs: 1,
    }),
    saveChart: async () => "chart_1",
    today: () => "2026-12-04",
    recordForecast: async () => undefined,
    accuracy: async () => ({
        compared_days: 0,
        pending: 0,
        overall: null,
        items: [],
        recent: [],
    }),
    ...overrides,
});

type LooseTool = {
    invoke: (input: Record<string, unknown>) => Promise<unknown>;
};

function toolsFor(ctx: AnalystContext): Record<string, LooseTool> {
    return Object.fromEntries(
        analystTools(ctx).map((t) => [t.name, t as unknown as LooseTool]),
    );
}

describe("sales file parsing", () => {
    it("reads ISO, day-first, month-name dates and rejects impossible ones", () => {
        assert.equal(parseDate("2026-08-06"), "2026-08-06");
        assert.equal(parseDate("07/11/2026", "dmy"), "2026-11-07");
        assert.equal(parseDate("07/11/2026", "mdy"), "2026-07-11");
        assert.equal(parseDate("6 Aug 2026"), "2026-08-06");
        assert.equal(parseDate("Aug 6, 2026"), "2026-08-06");
        assert.equal(parseDate("31/02/2026"), null);
        assert.equal(parseDate("hello"), null);
        assert.equal(detectDateOrder(["01/02/2026", "13/02/2026"]), "dmy");
        assert.equal(detectDateOrder(["02/13/2026"]), "mdy");
    });

    it("normalises a long file with units and waste into continuous daily series", () => {
        assert.equal(cafe.layout, "long");
        assert.deepEqual(cafe.mapping.quantity, "quantity_sold");
        assert.deepEqual(cafe.mapping.wasted, "quantity_wasted");
        const milk = cafe.frame.series.find((s) => s.item === "Milk");
        assert.equal(milk?.unit, "litres");
        assert.ok(milk?.wasted);
        assert.equal(cafe.frame.dates[0], "2026-08-06");
        for (let i = 1; i < cafe.frame.dates.length; i++) {
            assert.equal(
                cafe.frame.dates[i],
                addDays(cafe.frame.dates[i - 1], 1),
            );
        }
        for (const s of cafe.frame.series)
            assert.equal(s.sold.length, cafe.frame.dates.length);
    });

    it("normalises a wide file (one column per product)", () => {
        const wide = normaliseSales("wide.csv", wideCsv(20));
        assert.equal(wide.layout, "wide");
        assert.deepEqual(
            wide.frame.series.map((s) => s.item),
            ["tea_cups", "vadai"],
        );
        assert.equal(wide.frame.series[0].sold[3], 13);
    });

    it("cleans the messy sample: mixed date formats, renamed columns, no dates in July", () => {
        const messy = normaliseSales(
            "cafe_sales_messy.csv",
            sample("cafe_sales_messy.csv"),
        );
        assert.equal(messy.mapping.item, "Product");
        assert.equal(messy.mapping.quantity, "Qty Sold");
        assert.ok(
            messy.frame.dates[0] >= "2026-08-01",
            `starts ${messy.frame.dates[0]}`,
        );
    });

    it("rejects files that are too short, undated or not CSV", () => {
        assert.throws(
            () => normaliseSales("short.csv", wideCsv(10)),
            /at least 14 days/,
        );
        assert.throws(
            () => normaliseSales("x.csv", "item,qty\nTea,3\nCoffee,4"),
            /date column/,
        );
        assert.throws(
            () => normaliseSales("x.xlsx", "date,tea\n2026-01-01,1"),
            DataError,
        );
    });

    it("writes the frame back as CSV for the sandbox", () => {
        const csv = frameToCsv(cafe.frame);
        assert.ok(csv.startsWith("date,item,quantity,wasted\n"));
        assert.equal(
            csv.trim().split("\n").length,
            1 + cafe.frame.dates.length * cafe.frame.series.length,
        );
    });
});

describe("sales analysis", () => {
    it("profile ranks products by total and reports the range", () => {
        const p = profile(cafe.frame);
        assert.equal(p.start_date, "2026-08-06");
        assert.equal(p.item_count, cafe.frame.series.length);
        assert.ok(p.items[0].total >= p.items[1].total);
        assert.equal(p.has_waste_data, true);
    });

    it("query totals match the raw file", () => {
        const raw = sample("cafe_sales.csv");
        const result = query(cafe.frame, {
            item: "milk",
            start_date: "2026-11-01",
            end_date: "2026-11-30",
            group_by: "month",
            metric: "sum",
            field: "sold",
        });
        assert.equal(result.item, "Milk");
        assert.equal(
            result.total,
            Math.round(
                rawTotals(raw, "Milk", "2026-11-01", "2026-11-30") * 10,
            ) / 10,
        );
        assert.deepEqual(result.date_range, ["2026-11-01", "2026-11-30"]);
    });

    it("weekday grouping is ordered Mon..Sun and unknown items fail clearly", () => {
        const byDay = query(cafe.frame, {
            group_by: "weekday",
            metric: "mean",
            field: "sold",
        });
        assert.deepEqual(
            byDay.rows.map((r) => r.group),
            ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
        );
        assert.throws(
            () =>
                query(cafe.frame, {
                    item: "Pizza",
                    group_by: "item",
                    metric: "sum",
                    field: "sold",
                }),
            /Unknown item/,
        );
    });

    it("trends and waste cover every product", () => {
        assert.equal(trends(cafe.frame).items.length, cafe.frame.series.length);
        const w = waste(cafe.frame);
        assert.equal(w.available, true);
        assert.equal(w.items?.length, cafe.frame.series.length);
    });

    it("baseline forecast uses same-weekday percentiles, ordered low ≤ expected ≤ p70 ≤ high", () => {
        assert.equal(percentile([1, 2, 3, 4], 50), 2.5);
        const frame: SalesFrame = normaliseSales("wide.csv", wideCsv(28)).frame;
        const vadai = frame.series[1];
        const tuesday = "2026-02-03";
        const day = baselineDay(frame, vadai, tuesday);
        assert.equal(day.expected, 40);
        const wednesday = baselineDay(frame, vadai, "2026-02-04");
        assert.equal(wednesday.expected, 20);
        assert.ok(
            day.low <= day.expected &&
                day.expected <= day.p70 &&
                day.p70 <= day.high,
        );
    });
});

describe("data analyst tools", () => {
    const file = { id: "d1", name: "cafe_sales.csv", frame: cafe.frame };

    it("forecast defaults to the day after the data and reports model and staleness", async () => {
        const ctx = new AnalystContext([file], stubPorts());
        const out = (await toolsFor(ctx).forecast.invoke({
            items: ["milk"],
        })) as Record<string, unknown>;
        assert.equal(out.model, "stub");
        assert.equal(out.last_date_in_data, "2026-12-03");
        assert.match(
            String((out.window as { start: string }).start),
            /^2026-12-05/,
        );
        assert.equal((out.products as unknown[]).length, 1);
        assert.equal(ctx.forecasts.length, 1);
    });

    it("forecast refuses past days, ranges over 31 days and unknown products", async () => {
        const tools = toolsFor(new AnalystContext([file], stubPorts()));
        const past = (await tools.forecast.invoke({
            start_date: "2026-11-20",
        })) as { error: string };
        assert.match(past.error, /already has actual sales/);
        const long = (await tools.forecast.invoke({
            start_date: "2026-12-05",
            end_date: "2027-01-20",
        })) as { error: string };
        assert.match(long.error, /at most 31 days/);
        const unknown = (await tools.forecast.invoke({ items: ["pizza"] })) as {
            error: string;
        };
        assert.match(unknown.error, /No product like 'pizza'/);
    });

    it("tools explain when no file is attached or the file name is ambiguous", async () => {
        const none = toolsFor(new AnalystContext([], stubPorts()));
        assert.match(
            ((await none.dataset_overview.invoke({})) as { error: string })
                .error,
            /No sales file is attached/,
        );
        const two = toolsFor(
            new AnalystContext(
                [file, { ...file, id: "d2", name: "bakery_sales.csv" }],
                stubPorts(),
            ),
        );
        assert.match(
            ((await two.dataset_overview.invoke({})) as { error: string })
                .error,
            /Several files are attached/,
        );
        assert.equal(
            (
                (await two.dataset_overview.invoke({ file: "bakery" })) as {
                    file: string;
                }
            ).file,
            "bakery_sales.csv",
        );
    });

    it("run_python sends every attached file as CSV and saves charts", async () => {
        let sent: Record<string, string> = {};
        const ctx = new AnalystContext(
            [file],
            stubPorts({
                runPython: async (_code, files) => {
                    sent = files;
                    return {
                        ok: true,
                        stdout: "",
                        result: null,
                        error: null,
                        images: ["iVBORw0KGgo="],
                        durationMs: 1,
                    };
                },
            }),
        );
        const out = (await toolsFor(ctx).run_python.invoke({
            code: "df.plot()",
        })) as { charts?: string };
        assert.deepEqual(Object.keys(sent), ["cafe_sales.csv"]);
        assert.match(out.charts ?? "", /1 chart/);
        assert.deepEqual(ctx.chartIds, ["chart_1"]);
        assert.deepEqual(ctx.code, ["df.plot()"]);
    });
});
