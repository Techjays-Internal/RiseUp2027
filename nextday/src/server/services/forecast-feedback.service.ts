import "server-only";
import { datasetRepository as datasets } from "@server/repositories/dataset.repository";
import {
    type NewForecastRecord,
    forecastRecordRepository as records,
} from "@server/repositories/forecast-record.repository";
import type { RangeForecast } from "@server/services/forecast.service";
import {
    type AccuracyReport,
    itemKey,
    scoreForecasts,
} from "@server/utils/forecast-accuracy";

export function toRecords(
    result: RangeForecast,
    datasetId: string,
    source: NewForecastRecord["source"],
): NewForecastRecord[] {
    return Object.entries(result.days).flatMap(([item, days]) =>
        days.map((d) => ({
            itemKey: itemKey(item),
            item,
            date: d.date,
            expected: d.expected,
            low: d.low,
            high: d.high,
            p70: d.p70,
            model: result.model,
            source,
            datasetId,
        })),
    );
}

export async function recordForecast(
    userId: string,
    datasetId: string,
    result: RangeForecast,
    source: NewForecastRecord["source"],
) {
    try {
        await records.upsertMany(userId, toRecords(result, datasetId, source));
    } catch (error) {
        console.error(
            "[forecast] couldn't save the forecast for accuracy tracking:",
            error,
        );
    }
}

export async function forecastAccuracy(
    userId: string,
): Promise<AccuracyReport> {
    const [saved, files] = await Promise.all([
        records.listForUser(userId),
        datasets.listFull(userId),
    ]);
    const actuals = new Map<string, Map<string, number>>();
    for (const file of [...files].reverse()) {
        for (const s of file.series) {
            const byDate =
                actuals.get(itemKey(s.item)) ?? new Map<string, number>();
            file.dates.forEach((d, i) => {
                byDate.set(d, s.sold[i]);
            });
            actuals.set(itemKey(s.item), byDate);
        }
    }
    return scoreForecasts(saved, (item, date) =>
        actuals.get(itemKey(item))?.get(date),
    );
}
