import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, it } from "node:test";
import { CASES, DEFAULT_TODAY, type Truth } from "@evals/data-analyst/cases";
import {
    type CaseRun,
    evaluate,
    mentionsNumber,
} from "@evals/data-analyst/evaluators";
import { baselineRange } from "@server/services/forecast.service";
import { query } from "@server/utils/sales-analysis";
import { addDays, normaliseSales, weekday } from "@server/utils/sales-table";

const frame = normaliseSales(
    "cafe_sales.csv",
    readFileSync(
        join(
            import.meta.dirname,
            "..",
            "sample_data",
            "sales",
            "cafe_sales.csv",
        ),
        "utf8",
    ),
).frame;
const truth: Truth = {
    frames: { "cafe_sales.csv": frame },
    today: DEFAULT_TODAY,
};
const byId = (id: string) => {
    const c = CASES.find((x) => x.id === id);
    if (!c) throw new Error(id);
    return c;
};
const run = (
    report: string,
    tools: string[],
    extra: Partial<CaseRun> = {},
): CaseRun => ({
    finished: true,
    report,
    tools: tools.map((tool) => ({ tool, input: "{}" })),
    charts: 0,
    forecasts: [],
    ...extra,
});
const failing = (checks: ReturnType<typeof evaluate>) =>
    checks.filter((k) => !k.pass).map((k) => k.name);

describe("data analyst golden set", () => {
    it("has 10-15 unique cases, at least 3 hard", () => {
        assert.ok(CASES.length >= 10 && CASES.length <= 15);
        assert.equal(new Set(CASES.map((c) => c.id)).size, CASES.length);
        assert.ok(CASES.filter((c) => c.hard).length >= 3);
    });

    it("matches numbers written with separators or rounded to whole units", () => {
        assert.ok(mentionsNumber("You sold 1,234.5 litres", 1234.5));
        assert.ok(mentionsNumber("about 1235 litres", 1234.5));
        assert.ok(mentionsNumber("₹1,23,456 in total", 123456));
        assert.ok(!mentionsNumber("You sold 1,200 litres", 1234.5));
    });

    it("passes an exact answer and fails a wrong one", () => {
        const c = byId("milk-november-total");
        const total = query(frame, {
            item: "Milk",
            start_date: "2026-11-01",
            end_date: "2026-11-30",
            group_by: "month",
            metric: "sum",
            field: "sold",
        }).total;
        assert.deepEqual(
            failing(
                evaluate(
                    c,
                    truth,
                    run(`You sold ${total} litres of milk in November 2026.`, [
                        "query_sales",
                    ]),
                ),
            ),
            [],
        );
        const wrong = failing(
            evaluate(
                c,
                truth,
                run(`You sold ${total + 40} litres.`, ["run_python"]),
            ),
        );
        assert.ok(wrong.includes("calls query_sales"));
        assert.ok(
            wrong.some((n) => n.startsWith("report has the exact number")),
        );
    });

    it("checks the forecast window and that the reported p70 came from the forecast", () => {
        const c = byId("forecast-weekend");
        const saturday = (() => {
            let d = addDays(DEFAULT_TODAY, 1);
            while (weekday(d) !== 6) d = addDays(d, 1);
            return d;
        })();
        const result = {
            model: "stub",
            fallbackReason: null,
            days: baselineRange(frame, ["Tea"], saturday, addDays(saturday, 1)),
        };
        const expected = result.days.Tea[0].expected;
        const good = run(
            `Saturday: about ${expected} cups of tea.`,
            ["forecast"],
            {
                forecasts: [
                    { start: saturday, end: addDays(saturday, 1), result },
                ],
            },
        );
        assert.deepEqual(failing(evaluate(c, truth, good)), []);
        const wrongDays = run(
            `Saturday: about ${expected} cups of tea.`,
            ["forecast"],
            {
                forecasts: [
                    {
                        start: addDays(saturday, 7),
                        end: addDays(saturday, 8),
                        result,
                    },
                ],
            },
        );
        assert.ok(
            failing(evaluate(c, truth, wrongDays)).some((n) =>
                n.startsWith("forecasts "),
            ),
        );
    });

    it("hard cases catch a forecast for an unknown product and invented profit", () => {
        const pizza = byId("unknown-product");
        const invented = run(
            "You'll sell about 40 pizzas tomorrow.",
            ["forecast"],
            {
                forecasts: [
                    {
                        start: "2026-12-05",
                        end: "2026-12-05",
                        result: {
                            model: "stub",
                            fallbackReason: null,
                            days: { Pizza: [] },
                        },
                    },
                ],
            },
        );
        assert.ok(
            failing(evaluate(pizza, truth, invented)).includes(
                "makes no forecast",
            ),
        );
        const profit = byId("profit-without-prices");
        assert.ok(
            failing(
                evaluate(
                    profit,
                    truth,
                    run("Your profit was ₹42,000 in November.", [
                        "query_sales",
                    ]),
                ),
            ).length > 0,
        );
        assert.deepEqual(
            failing(
                evaluate(
                    profit,
                    truth,
                    run(
                        "I can't work out profit: the file has quantities but no prices or costs. Add a price column.",
                        [],
                    ),
                ),
            ),
            [],
        );
    });
});
