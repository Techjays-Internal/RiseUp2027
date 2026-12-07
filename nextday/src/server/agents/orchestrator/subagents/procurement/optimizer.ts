import "server-only";
import { normKey } from "@server/utils/marketplace-parse";
import type {
    Decision,
    DecisionLine,
    PurchaseLine,
    QuoteLine,
    UnfilledLine,
} from "@/lib/procurement";

export interface SellerQuote {
    seller_id: string;
    seller_name: string;
    lines: QuoteLine[];
}

type Offer = QuoteLine & { seller_id: string; seller_name: string };

const money = (n: number) => Math.round(n * 100) / 100;

export function listKeyFor(requestItem: string, listKeys: string[]) {
    const key = normKey(requestItem);
    if (listKeys.includes(key)) return key;
    const words = new Set(key.split(" "));
    const contained = listKeys
        .filter((k) => k?.split(" ").every((w) => words.has(w)))
        .sort((a, b) => b.split(" ").length - a.split(" ").length);
    if (!contained.length) return key;
    const best = contained[0].split(" ").length;
    const tied = contained.filter((k) => k.split(" ").length === best);
    return tied.length === 1 ? tied[0] : key;
}

export function decide(lines: PurchaseLine[], quotes: SellerQuote[]): Decision {
    const listKeys = lines.map((l) => normKey(l.item));
    const byItem = new Map<string, Offer[]>();
    for (const quote of quotes) {
        for (const line of quote.lines) {
            const key = listKeyFor(line.request_item, listKeys);
            byItem.set(key, [
                ...(byItem.get(key) ?? []),
                {
                    ...line,
                    seller_id: quote.seller_id,
                    seller_name: quote.seller_name,
                },
            ]);
        }
    }

    const chosen: DecisionLine[] = [];
    const unfilled: UnfilledLine[] = [];
    let total = 0;
    let baseline = 0;

    for (const line of lines) {
        const offers = [...(byItem.get(normKey(line.item)) ?? [])].sort(
            (a, b) => a.unit_price - b.unit_price || b.quantity - a.quantity,
        );
        if (!offers.length) {
            unfilled.push({
                item: line.item,
                quantity_missing: line.quantity,
                reason: "No seller quoted this item.",
            });
            continue;
        }
        const averagePrice =
            offers.reduce((sum, o) => sum + o.unit_price, 0) / offers.length;
        let need = line.quantity;
        for (const offer of offers) {
            if (need <= 0) break;
            const take = Math.min(need, offer.quantity);
            if (take <= 0) continue;
            const lineTotal = money(take * offer.unit_price);
            chosen.push({
                item: line.item,
                quantity: take,
                seller_id: offer.seller_id,
                seller_name: offer.seller_name,
                product: offer.product,
                catalog_item_id: offer.catalog_item_id,
                unit: offer.unit ?? line.unit,
                unit_price: offer.unit_price,
                line_total: lineTotal,
                alternatives: offers
                    .filter((o) => o !== offer)
                    .slice(0, 5)
                    .map((o) => ({
                        seller_name: o.seller_name,
                        unit_price: o.unit_price,
                        quantity: o.quantity,
                    })),
            });
            total += lineTotal;
            baseline += take * averagePrice;
            need -= take;
        }
        if (need > 0) {
            unfilled.push({
                item: line.item,
                quantity_missing: Math.round(need * 1000) / 1000,
                reason: "Not enough stock across sellers.",
            });
        }
    }

    total = money(total);
    baseline = money(baseline);
    return {
        lines: chosen,
        unfilled,
        total,
        baseline_total: chosen.length ? baseline : null,
        savings: chosen.length ? money(baseline - total) : null,
    };
}

const fmt = (n: number) =>
    n.toLocaleString("en-IN", {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2,
    });

export function rationale(decision: Decision, sellerCount: number) {
    if (!decision.lines.length) {
        return "No seller could supply any item on the list, so no orders were placed.";
    }
    const shops = new Set(decision.lines.map((l) => l.seller_id)).size;
    const pct = decision.baseline_total
        ? ((decision.savings ?? 0) / decision.baseline_total) * 100
        : 0;
    let text =
        `Compared quotes from ${sellerCount} seller(s) and bought each item at the lowest price, ` +
        `splitting the order across ${shops} shop(s). Total ${fmt(decision.total)}, ` +
        `${fmt(decision.savings ?? 0)} (${pct.toFixed(0)}%) less than paying the average quoted price.`;
    if (decision.unfilled.length)
        text += ` ${decision.unfilled.length} item(s) couldn't be fully sourced.`;
    return text;
}
