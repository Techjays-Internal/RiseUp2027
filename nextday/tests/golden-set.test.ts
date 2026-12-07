import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, it } from "node:test";
import { CASES, type ProcurementCase } from "@evals/procurement/cases";
import { evaluate } from "@evals/procurement/evaluators";
import { decide, type ProcurementState, placeOrders } from "@procurement/agent";
import { InMemoryProcurementPorts } from "@procurement/in-memory-ports";
import { search } from "@procurement/matching";
import { executeProcurementRun } from "@procurement/run";
import { parsePurchaseList } from "@server/utils/marketplace-parse";

const ROOT = join(import.meta.dirname, "..");
const SAMPLE = [
    ["seller_fresh_mart.csv", "Fresh Mart"],
    ["seller_city_wholesale.csv", "City Wholesale"],
    ["seller_daily_needs.csv", "Daily Needs Store"],
] as const;

function linesFor(c: ProcurementCase) {
    if (c.lines) return c.lines;
    const source = c.listCsv ?? "";
    const content = source.endsWith(".csv")
        ? readFileSync(join(ROOT, source), "utf8")
        : source;
    return parsePurchaseList("list.csv", content).lines;
}

async function portsFor(c: ProcurementCase) {
    const ports = new InMemoryProcurementPorts().addUser(
        "buyer",
        "Anbu's Tea Stall",
    );
    if (!c.sellers || c.sellers === "sample") {
        for (const [file, name] of SAMPLE)
            await ports.addSellerCsv(
                join(ROOT, "sample_data", "marketplace", file),
                name,
            );
    } else {
        for (const s of c.sellers) ports.addSeller(s.name, s.items);
    }
    return ports;
}

async function oracleRun(c: ProcurementCase) {
    const lines = linesFor(c);
    const ports = await portsFor(c);
    const forbidden = new Set(c.expect.forbiddenProducts ?? []);
    const sellers = [...ports.sellers.values()].map((s) => ({
        id: s.id,
        name: s.name,
    }));
    const quotes = await Promise.all(
        sellers.map(async (s) => {
            const catalog = (await ports.availableCatalog(s.id)).filter(
                (i) => !forbidden.has(i.product),
            );
            return {
                seller_id: s.id,
                seller_name: s.name,
                lines: lines.flatMap((l) => {
                    const [hit] = search(l.item, catalog);
                    return hit
                        ? [
                              {
                                  request_item: l.item,
                                  product: hit.product,
                                  unit: hit.unit,
                                  unit_price: hit.price,
                                  quantity: Math.min(l.quantity, hit.available),
                                  catalog_item_id: hit.catalog_item_id,
                              },
                          ]
                        : [];
                }),
            };
        }),
    );
    const state: ProcurementState = {
        runId: c.id,
        buyerId: "buyer",
        buyerName: "Anbu's Tea Stall",
        lines,
        sellers,
        quotes,
        decision: null,
        orderIds: [],
    };
    const decided = await decide(state, { ports });
    const placed = await placeOrders({ ...state, ...decided }, { ports });
    return evaluate(
        { ...c, lines },
        { ok: true, decision: placed.decision },
        ports,
    );
}

describe("procurement golden set", () => {
    it("has 10-15 cases with unique ids and at least one hard case", () => {
        assert.ok(CASES.length >= 10 && CASES.length <= 15);
        assert.equal(new Set(CASES.map((c) => c.id)).size, CASES.length);
        assert.ok(CASES.some((c) => c.hard));
    });

    for (const c of CASES) {
        it(`ideal quotes satisfy every expectation of ${c.id}`, async () => {
            const failed = (await oracleRun(c)).filter((k) => !k.pass);
            assert.deepEqual(
                failed.map((k) => `${k.name}: ${k.detail}`),
                [],
            );
        });
    }

    it("flags a wrong answer", async () => {
        const c = CASES.find(
            (x) => x.id === "look-alike-products",
        ) as ProcurementCase;
        const trap = { ...c, expect: { ...c.expect, forbiddenProducts: [] } };
        const checks = await oracleRun(trap);
        const ports = await portsFor(c);
        assert.ok(checks.every((k) => k.pass) || ports.orders.length === 0);
        const bad = evaluate(
            c,
            {
                ok: true,
                decision: {
                    lines: [
                        {
                            item: "Milk",
                            quantity: 20,
                            seller_id: "x",
                            seller_name: "Spice Corner",
                            product: "Milk Powder 500g",
                            catalog_item_id: "x",
                            unit_price: 30,
                            line_total: 600,
                            alternatives: [],
                        },
                    ],
                    unfilled: [],
                    total: 600,
                    baseline_total: 600,
                    savings: 0,
                },
            },
            ports,
        );
        const failing = bad.filter((k) => !k.pass).map((k) => k.name);
        assert.ok(failing.includes('never buys look-alike "Milk Powder 500g"'));
        assert.ok(failing.includes("every price is the catalog list price"));
    });

    it("runs the whole graph with an empty marketplace without any model call", async () => {
        const ports = new InMemoryProcurementPorts().addUser(
            "buyer",
            "Anbu's Tea Stall",
        );
        const result = await executeProcurementRun(
            {
                runId: "empty",
                buyerId: "buyer",
                lines: [{ item: "Milk", quantity: 10, unit: "litre" }],
            },
            ports,
        );
        assert.ok(result.ok);
        assert.deepEqual(
            ports.events.map((e) => e.type),
            ["run_started", "sellers_found", "decision", "run_completed"],
        );
        assert.equal(result.trace.totals().modelCalls, 0);
        assert.equal(ports.runs.get("empty")?.status, "completed");
    });
});
