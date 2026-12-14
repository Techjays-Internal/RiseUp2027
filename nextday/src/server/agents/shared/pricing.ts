import "server-only";

export interface ModelPrice {
    model: string;
    inputPerMTok: number;
    outputPerMTok: number;
}

export const PRICES: ModelPrice[] = [
    { model: "claude-fable-5-2", inputPerMTok: 8, outputPerMTok: 40 },
    { model: "claude-opus-5-5", inputPerMTok: 4, outputPerMTok: 20 },
    { model: "claude-opus-5", inputPerMTok: 5, outputPerMTok: 25 },
    { model: "claude-opus-4-8", inputPerMTok: 5, outputPerMTok: 25 },
    { model: "claude-sonnet-5-5", inputPerMTok: 2, outputPerMTok: 10 },
    { model: "claude-sonnet-5", inputPerMTok: 2, outputPerMTok: 10 },
    { model: "claude-sonnet-4-6", inputPerMTok: 3, outputPerMTok: 15 },
    { model: "claude-haiku-5-5", inputPerMTok: 0.1, outputPerMTok: 0.5 },
    { model: "claude-haiku-4-5", inputPerMTok: 1, outputPerMTok: 5 },
];

export const ALIASES: Record<string, string> = {
    claude: "claude-opus-5-5",
    opus: "claude-opus-5-5",
    sonnet: "claude-sonnet-5-5",
    haiku: "claude-haiku-5-5",
};

export const PRICES_AS_OF = "2026-11-03";

export function priceFor(modelId: string | undefined): ModelPrice {
    const id = (modelId ?? "claude").toLowerCase().replace(/^claude\//, "");
    const resolved = ALIASES[id] ?? id;
    return (
        PRICES.find((p) => resolved.startsWith(p.model)) ??
        (PRICES.find((p) => p.model === ALIASES.claude) as ModelPrice)
    );
}

export function costUsd(price: ModelPrice, inputTokens = 0, outputTokens = 0) {
    return (
        (inputTokens * price.inputPerMTok +
            outputTokens * price.outputPerMTok) /
        1_000_000
    );
}
