import "server-only";
import type { SalesFrame, SalesSeries } from "@/lib/datasets";
import { DataError, parseNumber, readTable } from "./marketplace-parse";

const DATE_NAMES = new Set([
    "date",
    "day",
    "sale_date",
    "sales_date",
    "order_date",
    "business_date",
    "dt",
]);
const ITEM_NAMES = new Set([
    "item",
    "item_name",
    "product",
    "product_name",
    "name",
    "sku",
    "menu_item",
    "category",
]);
const QTY_HINTS = [
    "quantity_sold",
    "qty_sold",
    "units_sold",
    "sold",
    "quantity",
    "qty",
    "units",
    "sales",
    "count",
];
const WASTE_HINTS = ["waste", "wasted", "leftover", "unsold", "spoil"];
const UNIT_NAMES = new Set(["unit", "units_of_measure", "uom"]);

export const MIN_DAYS = 14;
export const MAX_ROWS = 50_000;
export const MAX_CELLS = 120_000;
const DAY_MS = 86_400_000;

export interface LoadedSales {
    frame: SalesFrame;
    layout: "long" | "wide";
    mapping: Record<string, string | string[] | null>;
    warnings: string[];
}

const norm = (header: string) =>
    String(header)
        .trim()
        .toLowerCase()
        .replace(/[^a-z0-9]+/g, "_")
        .replace(/^_+|_+$/g, "");

const pad = (n: number) => String(n).padStart(2, "0");

function isoDate(year: number, month: number, day: number) {
    const date = new Date(Date.UTC(year, month - 1, day));
    if (
        date.getUTCFullYear() !== year ||
        date.getUTCMonth() !== month - 1 ||
        date.getUTCDate() !== day
    )
        return null;
    return `${year}-${pad(month)}-${pad(day)}`;
}

const MONTHS = [
    "jan",
    "feb",
    "mar",
    "apr",
    "may",
    "jun",
    "jul",
    "aug",
    "sep",
    "oct",
    "nov",
    "dec",
];

export type DateOrder = "dmy" | "mdy";

const SLASHED = /^(\d{1,2})[-/.](\d{1,2})[-/.](\d{2}|\d{4})(?:\s.*)?$/;

export function detectDateOrder(values: string[]): DateOrder {
    for (const value of values) {
        const m = value.trim().match(SLASHED);
        if (m && Number(m[1]) > 12) return "dmy";
        if (m && Number(m[2]) > 12) return "mdy";
    }
    return "dmy";
}

export function parseDate(
    value: string | undefined,
    order: DateOrder = "dmy",
): string | null {
    const text = (value ?? "").trim();
    if (!text) return null;
    let m = text.match(/^(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})(?:[T\s].*)?$/);
    if (m) return isoDate(Number(m[1]), Number(m[2]), Number(m[3]));
    m = text.match(SLASHED);
    if (m) {
        const a = Number(m[1]);
        const b = Number(m[2]);
        const year = m[3].length === 2 ? 2000 + Number(m[3]) : Number(m[3]);
        return order === "dmy"
            ? (isoDate(year, b, a) ?? isoDate(year, a, b))
            : (isoDate(year, a, b) ?? isoDate(year, b, a));
    }
    m = text.match(/^(\d{1,2})[\s-]([a-z]{3})[a-z]*[\s-,]+(\d{4})$/i);
    if (m) {
        const month = MONTHS.indexOf(m[2].toLowerCase()) + 1;
        return month ? isoDate(Number(m[3]), month, Number(m[1])) : null;
    }
    m = text.match(/^([a-z]{3})[a-z]*\s+(\d{1,2}),?\s+(\d{4})$/i);
    if (m) {
        const month = MONTHS.indexOf(m[1].toLowerCase()) + 1;
        return month ? isoDate(Number(m[3]), month, Number(m[2])) : null;
    }
    return null;
}

export const addDays = (iso: string, days: number) =>
    new Date(Date.parse(`${iso}T00:00:00Z`) + days * DAY_MS)
        .toISOString()
        .slice(0, 10);

export const daysBetween = (from: string, to: string) =>
    Math.round(
        (Date.parse(`${to}T00:00:00Z`) - Date.parse(`${from}T00:00:00Z`)) /
            DAY_MS,
    );

export const weekday = (iso: string) =>
    new Date(`${iso}T00:00:00Z`).getUTCDay();

function share(values: string[], test: (v: string) => boolean) {
    const filled = values.filter((v) => v.trim() !== "");
    return filled.length ? filled.filter(test).length / filled.length : 0;
}

const isNumeric = (v: string) =>
    parseNumber(v) !== null &&
    /^[\s₹$€£]*-?[\d,]*\.?\d+\s*[a-z%]*$/i.test(v.trim());

function pick(columns: string[], hints: string[]) {
    for (const hint of hints) {
        const exact = columns.find((c) => norm(c) === hint);
        if (exact) return exact;
    }
    for (const hint of hints) {
        const partial = columns.find((c) => norm(c).includes(hint));
        if (partial) return partial;
    }
    return null;
}

const amount = (value: string | undefined) => {
    const n = parseNumber(value);
    return n === null || Number.isNaN(n) ? 0 : Math.max(0, n);
};

export function normaliseSales(filename: string, content: string): LoadedSales {
    const table = readTable(filename, content);
    if (table.rows.length > MAX_ROWS) {
        throw new DataError(
            `The file has ${table.rows.length.toLocaleString("en-IN")} rows; the limit is ${MAX_ROWS.toLocaleString("en-IN")}.`,
        );
    }
    const column = (name: string) => table.rows.map((r) => r[name] ?? "");
    const dateCol =
        table.headers.find((h) => DATE_NAMES.has(norm(h))) ??
        table.headers.find(
            (h) => share(column(h), (v) => parseDate(v) !== null) > 0.9,
        );
    if (!dateCol)
        throw new DataError("Couldn't find a date column. Name it 'date'.");

    const warnings: string[] = [];
    const order = detectDateOrder(column(dateCol));
    const rows = table.rows.flatMap((row) => {
        const date = parseDate(row[dateCol], order);
        return date ? [{ date, row }] : [];
    });
    if (!rows.length)
        throw new DataError(`No valid dates in column '${dateCol}'.`);
    const skipped = table.rows.length - rows.length;
    if (skipped)
        warnings.push(`${skipped} row(s) without a valid date were skipped.`);

    const other = table.headers.filter((h) => h !== dateCol);
    const itemCol = other.find((h) => ITEM_NAMES.has(norm(h))) ?? null;
    const sold = new Map<string, Map<string, number>>();
    const wasted = new Map<string, Map<string, number>>();
    const units = new Map<string, string>();
    const add = (
        target: Map<string, Map<string, number>>,
        item: string,
        date: string,
        value: number,
    ) => {
        const byDate = target.get(item) ?? new Map<string, number>();
        byDate.set(date, (byDate.get(date) ?? 0) + value);
        target.set(item, byDate);
    };
    let layout: LoadedSales["layout"];
    let mapping: LoadedSales["mapping"];

    if (itemCol) {
        const numeric = other.filter(
            (h) => h !== itemCol && share(column(h), isNumeric) > 0.9,
        );
        const wasteCol = pick(numeric, WASTE_HINTS);
        const rest = numeric.filter((c) => c !== wasteCol);
        const qtyCol = pick(rest, QTY_HINTS) ?? rest[0] ?? null;
        if (!qtyCol)
            throw new DataError(
                "Found an item column but no numeric quantity column (e.g. 'quantity_sold').",
            );
        const unitCol = other.find((h) => UNIT_NAMES.has(norm(h))) ?? null;
        for (const { date, row } of rows) {
            const item = (row[itemCol] ?? "").trim();
            if (!item) continue;
            add(sold, item, date, amount(row[qtyCol]));
            if (wasteCol) add(wasted, item, date, amount(row[wasteCol]));
            const unit = unitCol ? row[unitCol]?.trim() : "";
            if (unit && !units.has(item)) units.set(item, unit);
        }
        layout = "long";
        mapping = {
            date: dateCol,
            item: itemCol,
            quantity: qtyCol,
            wasted: wasteCol,
            unit: unitCol,
        };
    } else {
        const numeric = other.filter((h) => share(column(h), isNumeric) > 0.9);
        if (!numeric.length) {
            throw new DataError(
                "No numeric columns found. Add a quantity column per item, or an 'item' + 'quantity' pair.",
            );
        }
        for (const { date, row } of rows) {
            for (const col of numeric)
                add(sold, col.trim(), date, amount(row[col]));
        }
        layout = "wide";
        mapping = { date: dateCol, items: numeric };
    }
    if (!sold.size) throw new DataError("No products found in the file.");

    const allDates = rows.map((r) => r.date).sort();
    const first = allDates[0];
    const span = daysBetween(first, allDates[allDates.length - 1]) + 1;
    if (span < MIN_DAYS)
        throw new DataError(
            `Only ${span} days of data. Upload at least ${MIN_DAYS} days (60+ works best).`,
        );
    if (span * sold.size > MAX_CELLS) {
        throw new DataError(
            "The file covers too many days × products. Upload fewer products or a shorter period.",
        );
    }
    const dates = Array.from({ length: span }, (_, i) => addDays(first, i));
    const covered = new Set(allDates).size;
    if (covered < span)
        warnings.push(`${span - covered} missing day(s) were filled with 0.`);

    const series: SalesSeries[] = [...sold.keys()].sort().map((item) => {
        const s: SalesSeries = {
            item,
            sold: dates.map((d) => sold.get(item)?.get(d) ?? 0),
        };
        const unit = units.get(item);
        if (unit) s.unit = unit;
        if (wasted.size)
            s.wasted = dates.map((d) => wasted.get(item)?.get(d) ?? 0);
        return s;
    });
    return { frame: { dates, series }, layout, mapping, warnings };
}

export function frameToCsv(frame: SalesFrame) {
    const hasWaste = frame.series.some((s) => s.wasted);
    const lines = [
        hasWaste ? "date,item,quantity,wasted" : "date,item,quantity",
    ];
    const quote = (v: string) =>
        /[",\n]/.test(v) ? `"${v.replace(/"/g, '""')}"` : v;
    frame.dates.forEach((date, i) => {
        for (const s of frame.series) {
            const base = `${date},${quote(s.item)},${s.sold[i]}`;
            lines.push(hasWaste ? `${base},${s.wasted?.[i] ?? 0}` : base);
        }
    });
    return `${lines.join("\n")}\n`;
}

export { DataError };
