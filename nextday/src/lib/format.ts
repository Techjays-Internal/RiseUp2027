const relative = new Intl.RelativeTimeFormat("en", { numeric: "auto" });
const shortDate = new Intl.DateTimeFormat("en-IN", {
    day: "numeric",
    month: "short",
});

export function formatRelative(iso: string, now = Date.now()) {
    const seconds = Math.round((new Date(iso).getTime() - now) / 1000);
    const abs = Math.abs(seconds);
    if (abs < 60) return "Just now";
    if (abs < 3600) return relative.format(Math.round(seconds / 60), "minute");
    if (abs < 86_400)
        return relative.format(Math.round(seconds / 3600), "hour");
    if (abs < 7 * 86_400)
        return relative.format(Math.round(seconds / 86_400), "day");
    return shortDate.format(new Date(iso));
}

const rupees = new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 2,
});

export function formatMoney(value: number | null | undefined) {
    return value === null || value === undefined ? "—" : rupees.format(value);
}

export function formatQty(value: number, unit?: string) {
    const n = Number.isInteger(value)
        ? String(value)
        : value.toFixed(2).replace(/\.?0+$/, "");
    return unit ? `${n} ${unit}` : n;
}
