import { readFile } from "node:fs/promises";
import { basename, join, resolve } from "node:path";
import { search } from "@procurement/matching";
import { llmEnv } from "@server/config/env";
import { parseCatalog } from "@server/utils/marketplace-parse";

const MAX_STEPS = 8;
const ROOT = resolve(import.meta.dirname, "..");

interface ToolCall {
    id: string;
    type: "function";
    function: { name: string; arguments: string };
}

type Message =
    | { role: "system" | "user"; content: string }
    | { role: "assistant"; content: string | null; tool_calls?: ToolCall[] }
    | { role: "tool"; tool_call_id: string; content: string };

const TOOLS = [
    {
        type: "function",
        function: {
            name: "search_catalog",
            description:
                "Find products in the catalog that match an item name.",
            parameters: {
                type: "object",
                properties: { query: { type: "string" } },
                required: ["query"],
            },
        },
    },
    {
        type: "function",
        function: {
            name: "submit_quote",
            description:
                "Submit the quote. Prices come from the catalog; quantity is capped at stock.",
            parameters: {
                type: "object",
                properties: {
                    lines: {
                        type: "array",
                        items: {
                            type: "object",
                            properties: {
                                request_item: { type: "string" },
                                catalog_item_id: { type: "string" },
                                quantity: { type: "number" },
                            },
                            required: [
                                "request_item",
                                "catalog_item_id",
                                "quantity",
                            ],
                        },
                    },
                },
                required: ["lines"],
            },
        },
    },
];

async function main() {
    const csv = resolve(
        process.argv[2] ??
            join(ROOT, "sample_data", "marketplace", "seller_fresh_mart.csv"),
    );
    const { rows } = parseCatalog(basename(csv), await readFile(csv, "utf8"));
    const catalog = rows.map((r, i) => ({
        catalog_item_id: `item_${i + 1}`,
        product: r.product,
        unit: r.unit,
        price: r.price,
        available: r.stock,
    }));
    const byId = new Map(catalog.map((c) => [c.catalog_item_id, c]));
    let quote: unknown[] = [];

    const handlers: Record<string, (args: Record<string, unknown>) => unknown> =
        {
            search_catalog: ({ query }) => {
                const hits = search(String(query ?? ""), catalog);
                return hits.length ? hits : { note: "No match in catalog." };
            },
            submit_quote: ({ lines }) => {
                if (!Array.isArray(lines))
                    throw new Error("lines must be an array");
                quote = lines.flatMap((l) => {
                    const item = byId.get(String(l.catalog_item_id));
                    return item
                        ? [
                              {
                                  request_item: l.request_item,
                                  product: item.product,
                                  unit_price: item.price,
                                  quantity: Math.min(
                                      Number(l.quantity),
                                      item.available,
                                  ),
                              },
                          ]
                        : [];
                });
                return { quoted: quote };
            },
        };

    const { OPENAI_BASE_URL, OPENAI_API_KEY, OPENAI_MODEL } = llmEnv();
    const messages: Message[] = [
        {
            role: "system",
            content: `You are the sales agent for ${basename(csv, ".csv")}. Search your catalog for each requested item, then call submit_quote once with only true matches. Then reply in 2 sentences.`,
        },
        {
            role: "user",
            content:
                "Please quote: Milk 150 litre, Sugar 40 kg, Cardamom 2 kg.",
        },
    ];

    for (let step = 1; step <= MAX_STEPS; step++) {
        const started = Date.now();
        const response = await fetch(`${OPENAI_BASE_URL}/chat/completions`, {
            method: "POST",
            headers: {
                "Content-Type": "application/json",
                Authorization: `Bearer ${OPENAI_API_KEY}`,
            },
            body: JSON.stringify({
                model: OPENAI_MODEL,
                messages,
                tools: TOOLS,
            }),
        });
        if (!response.ok)
            throw new Error(
                `Model call failed: HTTP ${response.status} ${await response.text()}`,
            );
        const data = await response.json();
        const message = data.choices[0].message as Extract<
            Message,
            { role: "assistant" }
        >;
        const usage = data.usage ?? {};
        console.log(
            `step ${step} model ${Date.now() - started}ms tokens in=${usage.prompt_tokens ?? "?"} out=${usage.completion_tokens ?? "?"} finish=${data.choices[0].finish_reason}`,
        );
        messages.push({
            role: "assistant",
            content: message.content ?? null,
            tool_calls: message.tool_calls,
        });

        if (!message.tool_calls?.length) {
            console.log(
                `\nfinal reply: ${message.content}\nquote: ${JSON.stringify(quote, null, 2)}`,
            );
            return;
        }
        for (const call of message.tool_calls) {
            const toolStarted = Date.now();
            let result: unknown;
            try {
                const fn = handlers[call.function.name];
                if (!fn) throw new Error(`Unknown tool ${call.function.name}`);
                result = fn(JSON.parse(call.function.arguments || "{}"));
            } catch (error) {
                result = { error: (error as Error).message };
            }
            console.log(
                `  tool ${call.function.name}(${call.function.arguments}) ${Date.now() - toolStarted}ms`,
            );
            messages.push({
                role: "tool",
                tool_call_id: call.id,
                content: JSON.stringify(result),
            });
        }
    }
    console.log(`Stopped after ${MAX_STEPS} steps without a final answer.`);
    process.exitCode = 1;
}

await main();
