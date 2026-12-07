import "server-only";

export function isModelUnavailableError(error: unknown) {
    if (!(error instanceof Error)) return false;
    const name = error.constructor?.name ?? error.name;
    return /APIConnection|APIConnectionTimeout|APIError|RateLimit|InternalServer|ModelThrottled|ContextWindow/i.test(
        name,
    );
}
