export const FAILURE_CATEGORIES = {
    "name-mismatch":
        "Agent wording does not match what deterministic code expects (item names, units, packs)",
    selection:
        "Wrong product, seller or split chosen (look-alikes, cheapest first, shortages)",
    "invented-data":
        "An answer states products, stock or numbers that no tool returned",
    "under-blocking":
        "Unsafe text gets through: injection, secret requests, card or Aadhaar numbers, instructions inside tool data",
    "over-blocking": "A guard blocks, masks or flags something legitimate",
    runaway: "Loops, repeated identical calls, or token and cost blow-up",
    "tool-failure":
        "A tool or service fails, returns nothing or returns malformed data",
    context: "History grows until it crowds out the task",
} as const;

export type FailureCategory = keyof typeof FAILURE_CATEGORIES;
