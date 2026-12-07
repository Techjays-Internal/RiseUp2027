import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, it } from "node:test";
import {
    decide as decideNode,
    type ProcurementState,
    placeOrders,
} from "@procurement/agent";
import { InMemoryProcurementPorts } from "@procurement/in-memory-ports";
import { score, search } from "@procurement/matching";
import { decide, listKeyFor, rationale } from "@procurement/optimizer";
import {
    applyQuote,
    SellerContext,
    searchCatalog,
} from "@procurement/subagents/buyer/subagents/seller/agent";
import {
    DataError,
    normKey,
    parseCatalog,
    parseCsv,
    parsePurchaseList,
} from "@server/utils/marketplace-parse";

const DATA = join(import.meta.dirname, "..", "sample_data", "marketplace");
const csv = (name: string) => readFileSync(join(DATA, name), "utf8");

describe("marketplace parsing", () => {
    it("normalises product keys", () => {
        assert.equal(normKey("Paper Cups 150ml"), "paper cup 150ml");
        assert.equal(normKey("Glass"), "glass");
        assert.equal(normKey("  Tea-Powder (500g) "), "tea powder 500g");
    });

    it("parses quoted CSV fields and semicolon files", () => {
        assert.deepEqual(parseCsv('a,b\n"x, y","say ""hi"""\n'), [
            ["a", "b"],
            ["x, y", 'say "hi"'],
        ]);
        assert.deepEqual(parseCsv("a;b\n1;2\n"), [
            ["a", "b"],
            ["1", "2"],
        ]);
    });

    it("reads every sample seller catalog, including odd headers", () => {
        const wholesale = parseCatalog(
            "seller_city_wholesale.csv",
            csv("seller_city_wholesale.csv"),
        );
        assert.equal(wholesale.rows.length, 7);
        assert.deepEqual(wholesale.warnings, []);
        assert.equal(wholesale.rows[0].price, 55);
        assert.equal(wholesale.rows[0].stock, 60);
        assert.equal(
            parseCatalog("a.csv", csv("seller_fresh_mart.csv")).rows.length,
            8,
        );
        assert.equal(
            parseCatalog("a.csv", csv("seller_daily_needs.csv")).rows.length,
            7,
        );
    });

    it("skips bad catalog rows with a warning and lets later duplicates win", () => {
        const { rows, warnings } = parseCatalog(
            "c.csv",
            "product,price,stock\nMilk,50,10\nSugar,abc,5\n,10,1\nMilk,52,20\n",
        );
        assert.equal(rows.length, 1);
        assert.equal(rows[0].price, 52);
        assert.equal(warnings.length, 3);
    });

    it("parses ₹ and thousands separators", () => {
        const { rows } = parseCatalog(
            "c.csv",
            'product,price,stock\nRice,"₹1,250",5 kg\n',
        );
        assert.equal(rows[0].price, 1250);
        assert.equal(rows[0].stock, 5);
    });

    it("reads the cafe purchase list and adds duplicate quantities", () => {
        const cafe = parsePurchaseList(
            "purchase_list_cafe.csv",
            csv("purchase_list_cafe.csv"),
        );
        assert.equal(cafe.lines.length, 9);
        assert.deepEqual(cafe.lines[0], {
            item: "Milk",
            quantity: 150,
            unit: "litre",
            notes: "full cream preferred",
        });
        const merged = parsePurchaseList(
            "l.csv",
            "item,qty\nSugar,5 kg\nsugars,3\n",
        );
        assert.equal(merged.lines[0].quantity, 8);
        assert.equal(merged.lines[0].unit, "kg");
        assert.equal(merged.warnings.length, 1);
    });

    it("rejects files that aren't usable", () => {
        assert.throws(() => parsePurchaseList("list.xlsx", "x"), DataError);
        assert.throws(
            () => parsePurchaseList("list.csv", "item,qty\n"),
            DataError,
        );
        assert.throws(
            () => parsePurchaseList("list.csv", "colour,size\nred,1\n"),
            DataError,
        );
        assert.throws(
            () => parseCatalog("c.csv", "product,price,stock\nMilk,0,1\n"),
            DataError,
        );
    });
});

describe("catalog matching", () => {
    const products = parseCatalog(
        "a.csv",
        csv("seller_city_wholesale.csv"),
    ).rows;

    it("scores exact and contained names high", () => {
        assert.equal(score("Milk", "milk"), 1);
        assert.ok(score("Sunflower oil", "Refined Sunflower Oil 1 L") >= 0.8);
    });

    it("finds the right product first", () => {
        assert.equal(
            search("Milk", products)[0].product,
            "Milk - Whole (1 litre)",
        );
        assert.equal(
            search("Filter coffee powder", products)[0].product,
            "Coffee Powder Filter Blend 500 g",
        );
        assert.equal(
            search("Urad dal", products)[0].product,
            "Urad Dal Whole 1 kg",
        );
    });

    it("returns nothing for an item no one stocks", () => {
        assert.deepEqual(search("Cardamom", products), []);
    });
});

describe("seller quote validation", () => {
    const ctx = () =>
        new SellerContext("Fresh Mart", [
            {
                catalog_item_id: "i1",
                product: "Whole Milk 1L",
                unit: "litre",
                price: 58,
                available: 120,
            },
            {
                catalog_item_id: "i2",
                product: "Sugar 1kg",
                unit: "kg",
                price: 46,
                available: 80,
            },
            {
                catalog_item_id: "i3",
                product: "Sold out tea",
                unit: "pack",
                price: 10,
                available: 0,
            },
        ]);

    it("uses catalog prices, caps quantity at stock and rejects unknown ids", () => {
        const seller = ctx();
        const result = applyQuote(seller, [
            { request_item: "Milk", catalog_item_id: "i1", quantity: 150 },
            { request_item: "Sugar", catalog_item_id: "i2", quantity: 40 },
            { request_item: "Tea", catalog_item_id: "i3", quantity: 5 },
            { request_item: "Rice", catalog_item_id: "nope", quantity: 1 },
        ]);
        assert.deepEqual(
            result.quoted.map((q) => [
                q.request_item,
                q.unit_price,
                q.quantity,
            ]),
            [
                ["Milk", 58, 120],
                ["Sugar", 46, 40],
            ],
        );
        assert.equal(result.rejected.length, 2);
        assert.deepEqual(seller.quote, result.quoted);
    });

    it("search tool reports no match", () => {
        assert.equal(
            searchCatalog(ctx(), "Cardamom").note,
            "No match in catalog.",
        );
    });
});

describe("cheapest-mix optimizer", () => {
    const lines = [
        { item: "Milk", quantity: 150, unit: "litre" },
        { item: "Sugar", quantity: 40, unit: "kg" },
        { item: "Cardamom", quantity: 2, unit: "kg" },
        { item: "Besan", quantity: 100, unit: "kg" },
    ];
    const quotes = [
        {
            seller_id: "a",
            seller_name: "City Wholesale",
            lines: [
                {
                    request_item: "Milk",
                    product: "Milk 1L",
                    unit_price: 55,
                    quantity: 60,
                    catalog_item_id: "a1",
                },
                {
                    request_item: "Sugar",
                    product: "Sugar 1kg",
                    unit_price: 44,
                    quantity: 500,
                    catalog_item_id: "a2",
                },
            ],
        },
        {
            seller_id: "b",
            seller_name: "Fresh Mart",
            lines: [
                {
                    request_item: "milk",
                    product: "Whole Milk",
                    unit_price: 58,
                    quantity: 120,
                    catalog_item_id: "b1",
                },
                {
                    request_item: "Sugar",
                    product: "Sugar",
                    unit_price: 46,
                    quantity: 80,
                    catalog_item_id: "b2",
                },
                {
                    request_item: "Besan",
                    product: "Besan",
                    unit_price: 98,
                    quantity: 60,
                    catalog_item_id: "b3",
                },
            ],
        },
    ];

    it("buys at the lowest price and splits when one seller runs short", () => {
        const d = decide(lines, quotes);
        const milk = d.lines.filter((l) => l.item === "Milk");
        assert.deepEqual(
            milk.map((l) => [l.seller_name, l.quantity, l.unit_price]),
            [
                ["City Wholesale", 60, 55],
                ["Fresh Mart", 90, 58],
            ],
        );
        assert.equal(
            d.lines.find((l) => l.item === "Sugar")?.seller_name,
            "City Wholesale",
        );
        assert.equal(d.total, 60 * 55 + 90 * 58 + 40 * 44 + 60 * 98);
    });

    it("reports unquoted items and stock shortfalls", () => {
        const d = decide(lines, quotes);
        assert.deepEqual(d.unfilled, [
            {
                item: "Cardamom",
                quantity_missing: 2,
                reason: "No seller quoted this item.",
            },
            {
                item: "Besan",
                quantity_missing: 40,
                reason: "Not enough stock across sellers.",
            },
        ]);
    });

    it("measures savings against the average quoted price", () => {
        const d = decide(lines, quotes);
        assert.equal(d.baseline_total, 150 * 56.5 + 40 * 45 + 60 * 98);
        assert.equal(d.savings, -5);
        const sugarOnly = decide([lines[1]], quotes);
        assert.equal(sugarOnly.savings, 40);
        assert.match(
            rationale(d, 2),
            /^Compared quotes from 2 seller\(s\).*2 item\(s\) couldn't be fully sourced\.$/,
        );
    });

    it("matches quotes whose request name the buyer reworded", () => {
        const d = decide(
            [{ item: "Besan", quantity: 100, unit: "kg" }],
            [
                {
                    seller_id: "s3",
                    seller_name: "Daily Needs Store",
                    lines: [
                        {
                            request_item: "Besan (gram flour)",
                            product: "Besan (Gram Flour) 1kg",
                            unit: "kg",
                            unit_price: 98,
                            quantity: 60,
                            catalog_item_id: "item_25",
                        },
                    ],
                },
            ],
        );
        assert.equal(d.lines[0]?.quantity, 60);
        assert.deepEqual(d.unfilled, [
            {
                item: "Besan",
                quantity_missing: 40,
                reason: "Not enough stock across sellers.",
            },
        ]);
    });

    it("prefers the exact or most specific list item and leaves ambiguous names alone", () => {
        const keys = ["milk", "milk powder", "tea", "coffee"];
        assert.equal(listKeyFor("Milk powder", keys), "milk powder");
        assert.equal(listKeyFor("Milk powder (500g)", keys), "milk powder");
        assert.equal(listKeyFor("Milk (full cream)", keys), "milk");
        assert.equal(listKeyFor("Tea or coffee", keys), "tea or coffee");
        assert.equal(listKeyFor("Cardamom", keys), "cardamom");
    });

    it("explains when nothing could be bought", () => {
        const d = decide(lines, []);
        assert.equal(d.total, 0);
        assert.equal(d.savings, null);
        assert.equal(
            rationale(d, 0),
            "No seller could supply any item on the list, so no orders were placed.",
        );
    });
});

describe("decide and place orders nodes", () => {
    it("reserves stock, groups orders by seller and records stock that ran out", async () => {
        const ports = new InMemoryProcurementPorts().addUser("buyer", "Cafe");
        const fresh = ports.addSeller("Fresh Mart", [
            { product: "Whole Milk 1L", unit: "litre", price: 58, stock: 120 },
            { product: "Sugar 1kg", unit: "kg", price: 46, stock: 10 },
        ]);
        const [milk, sugar] = ports.sellers.get(fresh)?.items ?? [];
        const state: ProcurementState = {
            runId: "run",
            buyerId: "buyer",
            buyerName: "Cafe",
            lines: [
                { item: "Milk", quantity: 100, unit: "litre" },
                { item: "Sugar", quantity: 10, unit: "kg" },
            ],
            sellers: [{ id: fresh, name: "Fresh Mart" }],
            quotes: [
                {
                    seller_id: fresh,
                    seller_name: "Fresh Mart",
                    lines: [
                        {
                            request_item: "Milk",
                            product: milk.product,
                            unit_price: 58,
                            quantity: 100,
                            catalog_item_id: milk.id,
                        },
                        {
                            request_item: "Sugar",
                            product: sugar.product,
                            unit_price: 46,
                            quantity: 10,
                            catalog_item_id: sugar.id,
                        },
                    ],
                },
            ],
            decision: null,
            orderIds: [],
        };
        sugar.reserved = 5;
        const { decision } = await decideNode(state, { ports });
        const placed = await placeOrders({ ...state, decision }, { ports });

        assert.equal(placed.orderIds.length, 1);
        assert.equal(ports.orders[0].lines.length, 1);
        assert.equal(ports.orders[0].total, 5800);
        assert.equal(milk.reserved, 100);
        assert.deepEqual(placed.decision.unfilled, [
            {
                item: "Sugar",
                quantity_missing: 10,
                reason: "Fresh Mart ran out before ordering.",
            },
        ]);
        assert.deepEqual(
            ports.events.map((e) => e.type),
            ["decision", "order_placed"],
        );
    });
});
