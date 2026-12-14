import "server-only";

export class HttpStatusError extends Error {
    constructor(
        readonly status: number,
        message: string,
    ) {
        super(message);
        this.name = "HttpStatusError";
    }
}

const TRANSIENT_STATUS = new Set([408, 429, 502, 503, 504]);
const TRANSIENT_CODES = new Set([
    "ECONNREFUSED",
    "ECONNRESET",
    "EPIPE",
    "ENOTFOUND",
    "EAI_AGAIN",
    "UND_ERR_SOCKET",
    "UND_ERR_CONNECT_TIMEOUT",
]);

export function isTransientError(error: unknown): boolean {
    if (!(error instanceof Error)) return false;
    if (error instanceof HttpStatusError)
        return TRANSIENT_STATUS.has(error.status);
    if (error.name === "TimeoutError" || error.name === "AbortError")
        return false;
    const code =
        (error as { code?: string }).code ??
        (error.cause as { code?: string } | undefined)?.code;
    if (code && TRANSIENT_CODES.has(code)) return true;
    const status = (error as { status?: number }).status;
    if (typeof status === "number") return TRANSIENT_STATUS.has(status);
    return error.name === "TypeError" && /fetch failed/i.test(error.message);
}

export interface RetryOptions {
    attempts?: number;
    baseMs?: number;
    maxMs?: number;
    retryable?: (error: unknown) => boolean;
    sleep?: (ms: number) => Promise<void>;
    random?: () => number;
    onRetry?: (info: {
        attempt: number;
        delayMs: number;
        error: unknown;
    }) => void;
}

export const backoffDelay = (
    attempt: number,
    baseMs: number,
    maxMs: number,
    random: () => number,
) =>
    Math.round(
        Math.min(maxMs, baseMs * 2 ** (attempt - 1)) * (0.5 + random() / 2),
    );

const wait = (ms: number) => new Promise<void>((done) => setTimeout(done, ms));

export async function withRetry<T>(
    task: (attempt: number) => Promise<T>,
    {
        attempts = 3,
        baseMs = 500,
        maxMs = 4000,
        retryable = isTransientError,
        sleep = wait,
        random = Math.random,
        onRetry,
    }: RetryOptions = {},
): Promise<T> {
    for (let attempt = 1; ; attempt++) {
        try {
            return await task(attempt);
        } catch (error) {
            if (attempt >= attempts || !retryable(error)) throw error;
            const delayMs = backoffDelay(attempt, baseMs, maxMs, random);
            onRetry?.({ attempt, delayMs, error });
            await sleep(delayMs);
        }
    }
}
