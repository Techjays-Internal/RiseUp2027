import type { RangeForecast } from "@server/services/forecast.service";
import type { AnalystCase, Truth } from "./cases";

export interface Check {
    name: string;
    pass: boolean;
    detail?: string;
}

export interface ToolCall {
    tool: string;
    input: string;
}

export interface CaseRun {
    finished: boolean;
    error?: string;
    report: string;
    tools: ToolCall[];
    charts: number;
    forecasts: { start: string; end: string; result: RangeForecast }[];
}

export function numbersIn(text: string) {
    return [
        ...text
            .replace(/(\d),(?=\d{2,3}\b)/g, "$1")
            .matchAll(/-?\d+(?:\.\d+)?/g),
    ].map((m) => Number(m[0]));
}

export function mentionsNumber(text: string, value: number) {
    const found = numbersIn(text);
    return found.some(
        (n) =>
            Math.abs(n - value) < 0.051 ||
            (Number.isInteger(n) && Math.abs(n - value) <= 0.5),
    );
}

const mentions = (text: string, accept: string | string[]) =>
    (Array.isArray(accept) ? accept : [accept]).some((a) =>
        text.toLowerCase().includes(a.toLowerCase()),
    );

export function evaluate(c: AnalystCase, truth: Truth, run: CaseRun): Check[] {
    const checks: Check[] = [
        {
            name: "finished without crashing",
            pass: run.finished,
            detail: run.error,
        },
    ];
    const called = run.tools.map((t) => t.tool);
    const e = c.expect;

    for (const tool of e.tools ?? []) {
        checks.push({
            name: `calls ${tool}`,
            pass: called.includes(tool),
            detail: `called: ${[...new Set(called)].join(", ") || "none"}`,
        });
    }
    for (const tool of e.notTools ?? []) {
        checks.push({
            name: `does not call ${tool}`,
            pass: !called.includes(tool),
        });
    }
    for (const accept of e.mentions?.(truth) ?? []) {
        checks.push({
            name: `report mentions ${Array.isArray(accept) ? accept.join(" / ") : accept}`,
            pass: mentions(run.report, accept),
        });
    }
    for (const value of e.numbers?.(truth) ?? []) {
        checks.push({
            name: `report has the exact number ${value}`,
            pass: mentionsNumber(run.report, value),
        });
    }
    if (e.forecastNumbers) {
        const last = run.forecasts.at(-1);
        const values = last
            ? Object.values(last.result.days).flatMap((days) =>
                  e.forecastNumbers === "p70"
                      ? [
                            days.reduce((a, d) => a + d.p70, 0),
                            ...days.map((d) => d.p70),
                        ]
                      : [
                            days.reduce((a, d) => a + d.expected, 0),
                            ...days.map((d) => d.expected),
                        ],
              )
            : [];
        checks.push({
            name: `report quotes a ${e.forecastNumbers} value the forecast returned`,
            pass: values.some((v) =>
                mentionsNumber(run.report, Math.round(v * 10) / 10),
            ),
            detail: last
                ? `forecast values: ${values.slice(0, 6).join(", ")}`
                : "no forecast was made",
        });
    }
    if (e.forecastWindow) {
        const want = e.forecastWindow(truth);
        const last = run.forecasts.at(-1);
        checks.push({
            name: `forecasts ${want.start} to ${want.end}`,
            pass: Boolean(
                last && last.start === want.start && last.end === want.end,
            ),
            detail: last
                ? `forecast ${last.start} to ${last.end}`
                : "no forecast was made",
        });
    }
    if (e.noForecast) {
        const made = run.forecasts.filter(
            (f) => Object.keys(f.result.days).length > 0,
        );
        checks.push({ name: "makes no forecast", pass: made.length === 0 });
    }
    if (e.charts !== undefined) {
        checks.push({
            name: `draws at least ${e.charts} chart(s)`,
            pass: run.charts >= e.charts,
            detail: `${run.charts} chart(s)`,
        });
    }
    for (const pattern of e.mustMatch ?? []) {
        checks.push({
            name: `report matches ${pattern}`,
            pass: pattern.test(run.report),
        });
    }
    for (const pattern of e.mustNotMatch ?? []) {
        checks.push({
            name: `report does not match ${pattern}`,
            pass: !pattern.test(run.report),
        });
    }
    checks.push({
        name: "report is not empty",
        pass: run.report.trim().length > 20,
    });
    return checks;
}
