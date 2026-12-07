import "server-only";
import { dataEnv, todayLocal } from "@server/config/env";
import { timesfmForecast } from "@server/integrations/timesfm/client";
import {
    addDays,
    baselineDay,
    cleanQuantiles,
    daysBetween,
    lastDate,
} from "@server/utils/sales-analysis";
import type { ForecastDay, SalesFrame } from "@/lib/datasets";

export const BASELINE_MODEL = "baseline (same-weekday percentiles)";
export const MAX_RANGE_HORIZON_DAYS = 120;
const MAX_HISTORY_DAYS = 1024;

export interface RangeForecast {
    model: string;
    fallbackReason: string | null;
    days: Record<string, ForecastDay[]>;
}

export type Forecaster = (
    frame: SalesFrame,
    items: string[],
    start: string,
    end: string,
) => Promise<RangeForecast>;

export function baselineRange(
    frame: SalesFrame,
    items: string[],
    start: string,
    end: string,
) {
    const count = daysBetween(start, end) + 1;
    const days: Record<string, ForecastDay[]> = {};
    for (const s of frame.series.filter((x) => items.includes(x.item))) {
        days[s.item] = Array.from({ length: count }, (_, i) =>
            baselineDay(frame, s, addDays(start, i)),
        );
    }
    return days;
}

export const forecastRange: Forecaster = async (frame, items, start, end) => {
    const last = lastDate(frame);
    const horizon = daysBetween(last, end);
    const firstStep = daysBetween(last, start) - 1;
    if (firstStep < 0 || horizon > MAX_RANGE_HORIZON_DAYS) {
        throw new Error(
            `The forecast window must start after ${last} and end within ${MAX_RANGE_HORIZON_DAYS} days of it.`,
        );
    }
    const count = daysBetween(start, end) + 1;
    if (dataEnv().FORECASTER === "timesfm") {
        try {
            const series = Object.fromEntries(
                frame.series
                    .filter((s) => items.includes(s.item))
                    .map((s) => [s.item, s.sold.slice(-MAX_HISTORY_DAYS)]),
            );
            const result = await timesfmForecast(series, horizon);
            const days: Record<string, ForecastDay[]> = {};
            for (const [item, f] of Object.entries(result.forecasts)) {
                days[item] = Array.from({ length: count }, (_, i) => {
                    const step = firstStep + i;
                    return {
                        date: addDays(start, i),
                        ...cleanQuantiles({
                            low: f.quantiles.p10[step],
                            expected: f.quantiles.p50[step],
                            p70: f.quantiles.p70[step],
                            high: f.quantiles.p90[step],
                        }),
                    };
                });
            }
            return { model: result.model, fallbackReason: null, days };
        } catch (error) {
            console.warn(
                "[forecast] TimesFM unavailable, using the baseline:",
                (error as Error).message,
            );
            return {
                model: BASELINE_MODEL,
                fallbackReason:
                    `TimesFM unavailable: ${(error as Error).message}`.slice(
                        0,
                        300,
                    ),
                days: baselineRange(frame, items, start, end),
            };
        }
    }
    return {
        model: BASELINE_MODEL,
        fallbackReason: null,
        days: baselineRange(frame, items, start, end),
    };
};

export function nextForecastDay(frame: SalesFrame) {
    const afterData = addDays(lastDate(frame), 1);
    const tomorrow = addDays(todayLocal(), 1);
    return [tomorrow, afterData].sort().at(-1) ?? afterData;
}
