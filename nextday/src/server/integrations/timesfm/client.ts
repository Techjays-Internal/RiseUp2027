import "server-only";
import { dataEnv } from "@server/config/env";
import { HttpStatusError, withRetry } from "@server/utils/retry";

export interface TimesfmSeriesForecast {
    mean: number[];
    quantiles: Record<string, number[]>;
}

export async function timesfmForecast(
    series: Record<string, number[]>,
    horizon: number,
) {
    const { TIMESFM_URL, TIMESFM_TIMEOUT_MS } = dataEnv();
    const response = await withRetry(async () => {
        const res = await fetch(new URL("/forecast", TIMESFM_URL), {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ horizon, series }),
            signal: AbortSignal.timeout(TIMESFM_TIMEOUT_MS),
        });
        if (!res.ok) {
            const detail = await res.text().catch(() => "");
            throw new HttpStatusError(
                res.status,
                `TimesFM service returned ${res.status}: ${detail.slice(0, 200)}`,
            );
        }
        return res;
    });
    const body = (await response.json()) as {
        model: string;
        forecasts: Record<string, TimesfmSeriesForecast>;
    };
    return body;
}

export async function timesfmStatus() {
    try {
        const response = await fetch(
            new URL("/health", dataEnv().TIMESFM_URL),
            {
                signal: AbortSignal.timeout(2000),
            },
        );
        const body = (await response.json()) as { status?: string };
        return body.status ?? "error";
    } catch {
        return "offline";
    }
}
