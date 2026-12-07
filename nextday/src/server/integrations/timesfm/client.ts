import "server-only";
import { dataEnv } from "@server/config/env";

export interface TimesfmSeriesForecast {
    mean: number[];
    quantiles: Record<string, number[]>;
}

export async function timesfmForecast(
    series: Record<string, number[]>,
    horizon: number,
) {
    const { TIMESFM_URL, TIMESFM_TIMEOUT_MS } = dataEnv();
    const response = await fetch(new URL("/forecast", TIMESFM_URL), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ horizon, series }),
        signal: AbortSignal.timeout(TIMESFM_TIMEOUT_MS),
    });
    if (!response.ok) {
        const detail = await response.text().catch(() => "");
        throw new Error(
            `TimesFM service returned ${response.status}: ${detail.slice(0, 200)}`,
        );
    }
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
