import "server-only";
import type { AnalystFile } from "@analyst/context";
import { todayLocal } from "@server/config/env";
import { HttpError } from "@server/http/errors";
import { toDatasetView } from "@server/mappers/dataset.mapper";
import type { DatasetDoc } from "@server/models/dataset.model";
import { datasetRepository as datasets } from "@server/repositories/dataset.repository";
import {
    daysBetween,
    lastDate,
    lastWeekAverage,
    profile,
} from "@server/utils/sales-analysis";
import { DataError, normaliseSales } from "@server/utils/sales-table";
import type {
    DatasetForecastView,
    DatasetView,
    SalesFrame,
} from "@/lib/datasets";
import { forecastRange, nextForecastDay } from "./forecast.service";
import { recordForecast } from "./forecast-feedback.service";

const MAX_DATASETS = 30;
export const MAX_ATTACHED = 4;
const STALE_AFTER_DAYS = 7;

const notFound = () =>
    new HttpError(
        404,
        "not_found",
        "This sales file doesn't exist or was deleted.",
    );
const frameOf = (d: Pick<DatasetDoc, "dates" | "series">): SalesFrame => ({
    dates: d.dates,
    series: d.series,
});

export async function uploadDataset(
    userId: string,
    filename: string,
    content: string,
): Promise<DatasetView> {
    if ((await datasets.countForUser(userId)) >= MAX_DATASETS) {
        throw new HttpError(
            400,
            "validation_error",
            `You can keep up to ${MAX_DATASETS} sales files. Delete an old one first.`,
        );
    }
    let loaded: ReturnType<typeof normaliseSales>;
    try {
        loaded = normaliseSales(filename, content);
    } catch (error) {
        if (error instanceof DataError)
            throw new HttpError(400, "validation_error", error.message);
        throw error;
    }
    const doc = await datasets.create(userId, {
        filename,
        layout: loaded.layout,
        mapping: loaded.mapping,
        warnings: loaded.warnings,
        dates: loaded.frame.dates,
        series: loaded.frame.series,
        profile: profile(loaded.frame),
    });
    return toDatasetView(doc);
}

export async function listDatasets(userId: string): Promise<DatasetView[]> {
    return (await datasets.listMeta(userId)).map(toDatasetView);
}

export async function deleteDataset(userId: string, datasetId: string) {
    if (!(await datasets.deleteForUser(userId, datasetId))) throw notFound();
}

export async function ownedDatasetIds(userId: string, ids: string[]) {
    const unique = [...new Set(ids)].slice(0, MAX_ATTACHED);
    const found = await datasets.findMany(userId, unique);
    const owned = new Set(found.map((d) => String(d._id)));
    return unique.filter((id) => owned.has(id));
}

export async function loadAnalystFiles(
    userId: string,
    ids: string[],
): Promise<AnalystFile[]> {
    if (!ids.length) return [];
    const docs = await datasets.findMany(userId, ids.slice(0, MAX_ATTACHED));
    const order = new Map(ids.map((id, i) => [id, i]));
    docs.sort(
        (a, b) =>
            (order.get(String(a._id)) ?? 0) - (order.get(String(b._id)) ?? 0),
    );
    const seen = new Map<string, number>();
    return docs.map((d) => {
        const count = (seen.get(d.filename) ?? 0) + 1;
        seen.set(d.filename, count);
        return {
            id: String(d._id),
            name: count > 1 ? `${d.filename} (${count})` : d.filename,
            frame: frameOf(d),
        };
    });
}

export async function datasetForecast(
    userId: string,
    datasetId: string,
): Promise<DatasetForecastView> {
    const doc = await datasets.findForUser(userId, datasetId);
    if (!doc) throw notFound();
    const frame = frameOf(doc);
    const target = nextForecastDay(frame);
    const items = frame.series.map((s) => s.item);
    const result = await forecastRange(frame, items, target, target);
    await recordForecast(userId, datasetId, result, "forecasts_page");
    const last = lastDate(frame);
    return {
        datasetId,
        filename: doc.filename,
        model: result.model,
        fallbackReason: result.fallbackReason,
        targetDate: target,
        lastDateInData: last,
        stale: daysBetween(last, todayLocal()) > STALE_AFTER_DAYS,
        items: frame.series
            .flatMap((s) => {
                const day = result.days[s.item]?.[0];
                return day
                    ? [
                          {
                              item: s.item,
                              ...(s.unit ? { unit: s.unit } : {}),
                              ...day,
                              last_7_day_avg: lastWeekAverage(s),
                          },
                      ]
                    : [];
            })
            .sort((a, b) => b.expected - a.expected),
    };
}
