import "server-only";
import { normKey } from "@server/utils/marketplace-parse";

function sequenceRatio(a: string, b: string) {
    if (!a.length && !b.length) return 1;
    const matches = (x: string, y: string): number => {
        if (!x.length || !y.length) return 0;
        let best = { len: 0, i: 0, j: 0 };
        const lengths: number[] = new Array(y.length + 1).fill(0);
        for (let i = 1; i <= x.length; i++) {
            let previous = 0;
            for (let j = 1; j <= y.length; j++) {
                const current = lengths[j];
                lengths[j] = x[i - 1] === y[j - 1] ? previous + 1 : 0;
                if (lengths[j] > best.len) best = { len: lengths[j], i, j };
                previous = current;
            }
        }
        if (!best.len) return 0;
        return (
            best.len +
            matches(
                x.slice(0, best.i - best.len),
                y.slice(0, best.j - best.len),
            ) +
            matches(x.slice(best.i), y.slice(best.j))
        );
    };
    return (2 * matches(a, b)) / (a.length + b.length);
}

export function score(query: string, product: string) {
    const a = normKey(query);
    const b = normKey(product);
    if (!a || !b) return 0;
    if (a === b) return 1;
    const ratio = sequenceRatio(a, b);
    const wa = new Set(a.split(" "));
    const wb = new Set(b.split(" "));
    const shared = [...wa].filter((w) => wb.has(w)).length;
    const overlap = shared / new Set([...wa, ...wb]).size;
    const contained = a.includes(b) || b.includes(a) ? 1 : 0;
    return (
        Math.round(
            Math.max(ratio, 0.55 * overlap + 0.45 * ratio, 0.85 * contained) *
                1000,
        ) / 1000
    );
}

export function search<T extends { product: string }>(
    query: string,
    items: T[],
    limit = 5,
    threshold = 0.45,
): (T & { match_score: number })[] {
    return items
        .map((item) => ({ ...item, match_score: score(query, item.product) }))
        .filter((item) => item.match_score >= threshold)
        .sort((x, y) => y.match_score - x.match_score)
        .slice(0, limit);
}
