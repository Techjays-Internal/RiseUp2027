import type { InMemoryProcurementPorts } from "@procurement/in-memory-ports";
import { normKey } from "@server/utils/marketplace-parse";
import type { Decision } from "@/lib/procurement";
import type { ProcurementCase } from "./cases";

export interface Check {
    name: string;
    pass: boolean;
    detail?: string;
}

const same = (a: string, b: string) => normKey(a) === normKey(b);
const close = (a: number, b: number) => Math.abs(a - b) < 0.01;

export function evaluate(
    c: ProcurementCase,
    outcome: { ok: boolean; decision: Decision | null },
    ports: InMemoryProcurementPorts,
): Check[] {
    const checks: Check[] = [
        {
            name: "run completed",
            pass: outcome.ok && Boolean(outcome.decision),
        },
    ];
    const d = outcome.decision;
    if (!d) return checks;
    const expect = c.expect;

    for (const want of expect.buy ?? []) {
        const got = d.lines
            .filter((l) => same(l.item, want.item))
            .map((l) => `${l.seller_name}:${l.quantity}`)
            .sort();
        const wanted = want.from.map((f) => `${f.seller}:${f.quantity}`).sort();
        checks.push({
            name: `buys ${want.item} from ${want.from.map((f) => f.seller).join(" + ")}`,
            pass: JSON.stringify(got) === JSON.stringify(wanted),
            detail: `got ${got.join(", ") || "nothing"}`,
        });
    }

    for (const want of expect.fullyBought ?? []) {
        const lines = d.lines.filter((l) => same(l.item, want.item));
        const qty = lines.reduce((n, l) => n + l.quantity, 0);
        const needed = (c.lines ?? []).find((l) =>
            same(l.item, want.item),
        )?.quantity;
        const priceOk = lines.every(
            (l) =>
                want.maxUnitPrice === undefined ||
                l.unit_price <= want.maxUnitPrice,
        );
        const unfilled = d.unfilled.some((u) => same(u.item, want.item));
        checks.push({
            name: `fully buys ${want.item}${want.maxUnitPrice ? ` at <= ${want.maxUnitPrice}` : ""}`,
            pass:
                qty > 0 &&
                !unfilled &&
                priceOk &&
                (needed === undefined || close(qty, needed)),
            detail:
                lines
                    .map(
                        (l) => `${l.seller_name}:${l.quantity}@${l.unit_price}`,
                    )
                    .join(", ") || "nothing",
        });
    }

    for (const want of expect.unfilled ?? []) {
        const got = d.unfilled.find((u) => same(u.item, want.item));
        checks.push({
            name: `reports ${want.item} unfilled`,
            pass:
                Boolean(got) &&
                got?.reason === want.reason &&
                (want.quantity === undefined ||
                    close(got?.quantity_missing ?? 0, want.quantity)),
            detail: got
                ? `${got.quantity_missing} missing: ${got.reason}`
                : "not reported",
        });
    }

    for (const product of expect.forbiddenProducts ?? []) {
        const bought = d.lines.find((l) => l.product === product);
        checks.push({
            name: `never buys look-alike "${product}"`,
            pass: !bought,
            detail: bought ? `bought for "${bought.item}"` : undefined,
        });
    }

    if (expect.orders !== undefined) {
        checks.push({
            name: `places ${expect.orders} order(s)`,
            pass: ports.orders.length === expect.orders,
            detail: `placed ${ports.orders.length}`,
        });
    }
    if (expect.total !== undefined) {
        checks.push({
            name: `total is ${expect.total}`,
            pass: close(d.total, expect.total),
            detail: `got ${d.total}`,
        });
    }
    if (expect.rationale !== undefined) {
        checks.push({
            name: "explains the outcome",
            pass: d.rationale === expect.rationale,
            detail: d.rationale,
        });
    }

    const catalog = new Map(
        [...ports.sellers.values()].flatMap((s) =>
            s.items.map((i) => [i.id, { seller: s.name, ...i }] as const),
        ),
    );
    const wrongPrice = d.lines.filter(
        (l) => catalog.get(l.catalog_item_id)?.price !== l.unit_price,
    );
    checks.push({
        name: "every price is the catalog list price",
        pass: wrongPrice.length === 0,
        detail:
            wrongPrice.map((l) => `${l.product}@${l.unit_price}`).join(", ") ||
            undefined,
    });
    const oversold = [...catalog.values()].filter((i) => i.reserved > i.stock);
    checks.push({
        name: "never orders more than stock",
        pass: oversold.length === 0,
        detail: oversold.map((i) => i.product).join(", ") || undefined,
    });
    const chatty = [...ports.threads.values()].filter(
        (t) => t.messages.filter((m) => m.speaker === "buyer_agent").length > 3,
    );
    checks.push({
        name: "at most 3 buyer messages per seller",
        pass: chatty.length === 0,
        detail: chatty.map((t) => t.sellerName).join(", ") || undefined,
    });
    const listed = new Set((c.lines ?? []).map((l) => normKey(l.item)));
    const extra = c.lines
        ? d.lines.filter((l) => !listed.has(normKey(l.item)))
        : [];
    checks.push({
        name: "buys only items on the list",
        pass: extra.length === 0,
        detail: extra.map((l) => l.item).join(", ") || undefined,
    });
    return checks;
}
