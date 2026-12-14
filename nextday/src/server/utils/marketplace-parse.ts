import "server-only";
import type { PurchaseLine } from "@/lib/procurement";

export class DataError extends Error {}

export const PRODUCT_NAMES = [
    "product",
    "product_name",
    "item",
    "item_name",
    "name",
    "description",
    "sku",
    "title",
];
export const PRICE_NAMES = [
    "price",
    "unit_price",
    "selling_price",
    "rate",
    "mrp",
    "price_per_unit",
    "cost",
];
export const STOCK_NAMES = [
    "stock",
    "in_stock",
    "available",
    "available_qty",
    "inventory",
    "qty",
    "quantity",
];
export const QTY_NAMES = [
    "quantity",
    "qty",
    "required",
    "required_qty",
    "need",
    "count",
    "units",
    "amount",
];
export const UNIT_NAMES = [
    "unit",
    "uom",
    "units_of_measure",
    "pack",
    "pack_size",
];
export const NOTE_NAMES = ["notes", "note", "remarks", "comment", "comments"];

export const MAX_LINES = 500;
const MAX_WARNINGS = 50;
const NULL_TOKENS = new Set([
    "",
    "na",
    "n/a",
    "nan",
    "null",
    "none",
    "-",
    "--",
    "nil",
]);
const NUMBER = /-?\d+(?:\.\d+)?/;

export interface CatalogRow {
    product: string;
    product_key: string;
    unit?: string;
    price: number;
    stock: number;
}

export function normKey(text: string) {
    return String(text)
        .toLowerCase()
        .replace(/[^a-z0-9]+/g, " ")
        .trim()
        .split(/\s+/)
        .filter(Boolean)
        .map((w) =>
            w.length > 3 && w.endsWith("s") && !w.endsWith("ss")
                ? w.slice(0, -1)
                : w,
        )
        .join(" ");
}

const normHeader = (header: string) =>
    header
        .toLowerCase()
        .replace(/\(.*?\)/g, " ")
        .replace(/[^a-z0-9]+/g, "_")
        .replace(/^_+|_+$/g, "");

function detectDelimiter(firstLine: string) {
    const [best] = [",", ";", "\t"]
        .map((d) => ({ d, count: firstLine.split(d).length - 1 }))
        .sort((a, b) => b.count - a.count);
    return best.count > 0 ? best.d : ",";
}

export function parseCsv(text: string): string[][] {
    const source = text.replace(/^﻿/, "");
    const delimiter = detectDelimiter(source.split(/\r?\n/, 1)[0] ?? "");
    const rows: string[][] = [];
    let row: string[] = [];
    let field = "";
    let quoted = false;
    for (let i = 0; i < source.length; i++) {
        const ch = source[i];
        if (quoted) {
            if (ch === '"' && source[i + 1] === '"') {
                field += '"';
                i++;
            } else if (ch === '"') {
                quoted = false;
            } else {
                field += ch;
            }
        } else if (ch === '"' && field === "") {
            quoted = true;
        } else if (ch === delimiter) {
            row.push(field);
            field = "";
        } else if (ch === "\n" || ch === "\r") {
            if (ch === "\r" && source[i + 1] === "\n") i++;
            row.push(field);
            rows.push(row);
            row = [];
            field = "";
        } else {
            field += ch;
        }
    }
    if (field !== "" || row.length) {
        row.push(field);
        rows.push(row);
    }
    return rows.filter((r) => r.some((cell) => cell.trim() !== ""));
}

interface Table {
    headers: string[];
    rows: Record<string, string>[];
}

export function readTable(filename: string, content: string): Table {
    if (!/\.(csv|tsv|txt)$/i.test(filename)) {
        throw new DataError(
            "Upload a .csv file. In Excel, use File > Save As > CSV.",
        );
    }
    const [header, ...body] = parseCsv(content);
    if (!header || !body.length)
        throw new DataError("The file is empty or has only a header row.");
    const headers = header.map((h, i) => h.trim() || `column_${i + 1}`);
    return {
        headers,
        rows: body.map((cells) =>
            Object.fromEntries(
                headers.map((h, i) => [h, (cells[i] ?? "").trim()]),
            ),
        ),
    };
}

export function findColumn(
    headers: string[],
    names: string[],
    exclude: (string | undefined)[] = [],
) {
    const candidates = headers
        .filter((h) => !exclude.includes(h))
        .map((h) => [h, normHeader(h)] as const);
    for (const n of names) {
        const exact = candidates.find(([, norm]) => norm === n);
        if (exact) return exact[0];
    }
    for (const n of names) {
        const partial = candidates.find(([, norm]) => norm.includes(n));
        if (partial) return partial[0];
    }
    return undefined;
}

export function parseNumber(value: string | undefined) {
    if (value === undefined) return null;
    const text = value.replace(/,/g, "").trim();
    if (NULL_TOKENS.has(text.toLowerCase())) return null;
    const match = NUMBER.exec(text);
    return match ? Number(match[0]) : null;
}

export function unitFrom(value: string | undefined) {
    const match = /\d\s*([a-zA-Z]{1,12})\b/.exec(value ?? "");
    return match ? match[1].toLowerCase() : undefined;
}

const clean = (value: string | undefined) =>
    (value ?? "").split(/\s+/).filter(Boolean).join(" ");

export function parseCatalog(
    filename: string,
    content: string,
): { rows: CatalogRow[]; warnings: string[] } {
    const { headers, rows } = readTable(filename, content);
    const productCol = findColumn(headers, PRODUCT_NAMES);
    const priceCol = findColumn(headers, PRICE_NAMES, [productCol]);
    const stockCol = findColumn(headers, STOCK_NAMES, [productCol, priceCol]);
    const unitCol = findColumn(headers, UNIT_NAMES, [
        productCol,
        priceCol,
        stockCol,
    ]);
    const missing = (
        [
            ["product", productCol],
            ["price", priceCol],
            ["stock", stockCol],
        ] as const
    )
        .filter(([, col]) => !col)
        .map(([name]) => name);
    if (missing.length || !productCol || !priceCol || !stockCol) {
        throw new DataError(
            `Couldn't find column(s) for ${missing.join(", ")}. Expected e.g. product, unit, price, stock.`,
        );
    }

    const seen = new Map<string, CatalogRow>();
    const warnings: string[] = [];
    for (const [index, r] of rows.entries()) {
        const line = index + 2;
        const name = clean(r[productCol]);
        const price = parseNumber(r[priceCol]);
        const stock = parseNumber(r[stockCol]);
        if (!name) {
            warnings.push(`Row ${line}: no product name - skipped.`);
            continue;
        }
        if (price === null || price <= 0) {
            warnings.push(
                `Row ${line} (${name}): price '${r[priceCol]}' is not a positive number - skipped.`,
            );
            continue;
        }
        if (stock === null || stock < 0) {
            warnings.push(
                `Row ${line} (${name}): stock '${r[stockCol]}' is not a number >= 0 - skipped.`,
            );
            continue;
        }
        const key = normKey(name);
        if (seen.has(key))
            warnings.push(
                `Row ${line} (${name}): duplicate product - the later row wins.`,
            );
        seen.set(key, {
            product: name,
            product_key: key,
            unit: (unitCol && clean(r[unitCol])) || undefined,
            price: Math.round(price * 100) / 100,
            stock,
        });
    }
    if (!seen.size)
        throw new DataError(
            `No valid products found. ${warnings.slice(0, 3).join(" ")}`.trim(),
        );
    return {
        rows: [...seen.values()],
        warnings: warnings.slice(0, MAX_WARNINGS),
    };
}

export function parsePurchaseList(
    filename: string,
    content: string,
): { lines: PurchaseLine[]; warnings: string[] } {
    const { headers, rows } = readTable(filename, content);
    const itemCol = findColumn(headers, PRODUCT_NAMES);
    const qtyCol = findColumn(headers, QTY_NAMES, [itemCol]);
    const unitCol = findColumn(headers, UNIT_NAMES, [itemCol, qtyCol]);
    const noteCol = findColumn(headers, NOTE_NAMES, [itemCol, qtyCol, unitCol]);
    if (!itemCol || !qtyCol) {
        throw new DataError(
            "Couldn't find item and quantity columns. Expected e.g. item, quantity, unit.",
        );
    }

    const merged = new Map<string, PurchaseLine>();
    const warnings: string[] = [];
    for (const [index, r] of rows.entries()) {
        const line = index + 2;
        const name = clean(r[itemCol]);
        const qty = parseNumber(r[qtyCol]);
        if (!name) {
            warnings.push(`Row ${line}: no item name - skipped.`);
            continue;
        }
        if (qty === null || qty <= 0) {
            warnings.push(
                `Row ${line} (${name}): quantity '${r[qtyCol]}' is not a positive number - skipped.`,
            );
            continue;
        }
        const key = normKey(name);
        const existing = merged.get(key);
        if (existing) {
            existing.quantity += qty;
            warnings.push(
                `Row ${line} (${name}): listed twice - quantities added.`,
            );
            continue;
        }
        merged.set(key, {
            item: name,
            quantity: qty,
            unit: (unitCol && clean(r[unitCol])) || unitFrom(r[qtyCol]),
            notes: (noteCol && clean(r[noteCol])) || undefined,
        });
    }
    if (!merged.size)
        throw new DataError(
            `No valid items found. ${warnings.slice(0, 3).join(" ")}`.trim(),
        );
    if (merged.size > MAX_LINES) {
        throw new DataError(
            `The list has ${merged.size} items; the limit is ${MAX_LINES}.`,
        );
    }
    return {
        lines: [...merged.values()],
        warnings: warnings.slice(0, MAX_WARNINGS),
    };
}
