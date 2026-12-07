// Token → money. Prices are US$ per 1M tokens (Google AI paid-tier list prices, standard context, text) and live here
// so they're easy to update. On the free tier the real bill is $0; these numbers are what the same run would cost on
// a paid key, which is what matters for budgeting and for the per-run cost cap.
export const PRICES_PER_M: Record<string, { input: number; output: number }> = {
  "gemini-2.5-flash": { input: 0.3, output: 2.5 },
  "gemini-2.5-flash-lite": { input: 0.1, output: 0.4 },
  "gemini-2.5-pro": { input: 1.25, output: 10 },
};
const FALLBACK = PRICES_PER_M["gemini-2.5-flash"];

export function priceFor(model: string) {
  const id = model.replace(/^google\//, "");
  return PRICES_PER_M[id] ?? FALLBACK;
}

export function costUsd(model: string, inputTokens = 0, outputTokens = 0): number {
  const p = priceFor(model);
  return (inputTokens * p.input + outputTokens * p.output) / 1_000_000;
}

export const fmtUsd = (usd: number) => (usd < 0.01 ? `$${usd.toFixed(5)}` : `$${usd.toFixed(4)}`);

/** Default per-run cap (equivalent paid cost). A normal page audit costs well under a cent. */
export const DEFAULT_MAX_COST_USD = Number(process.env.AUDIT_MAX_COST_USD ?? 0.05);
