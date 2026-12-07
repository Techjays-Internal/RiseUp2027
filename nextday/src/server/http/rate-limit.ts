import "server-only";
import { HttpError } from "./errors";

const globalForLimits = globalThis as typeof globalThis & {
    nextdayLimits?: Map<string, { count: number; resetAt: number }>;
};
globalForLimits.nextdayLimits ??= new Map();
const buckets = globalForLimits.nextdayLimits;

export function rateLimit(
    key: string,
    { limit, windowMs }: { limit: number; windowMs: number },
) {
    const now = Date.now();
    const bucket = buckets.get(key);
    if (!bucket || bucket.resetAt <= now) {
        buckets.set(key, { count: 1, resetAt: now + windowMs });
        if (buckets.size > 10_000) {
            for (const [k, b] of buckets)
                if (b.resetAt <= now) buckets.delete(k);
        }
        return;
    }
    bucket.count += 1;
    if (bucket.count > limit) {
        const retryAfter = Math.ceil((bucket.resetAt - now) / 1000);
        throw new HttpError(
            429,
            "rate_limited",
            `Too many attempts. Please try again in ${Math.ceil(retryAfter / 60)} minute${retryAfter > 60 ? "s" : ""}.`,
            undefined,
            { "Retry-After": String(retryAfter) },
        );
    }
}
