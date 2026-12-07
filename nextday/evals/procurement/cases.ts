import type { PurchaseLine } from "@/lib/procurement";

export interface CaseSeller {
    name: string;
    items: { product: string; unit?: string; price: number; stock: number }[];
}

export interface ProcurementCase {
    id: string;
    description: string;
    hard?: boolean;
    lines?: PurchaseLine[];
    listCsv?: string;
    sellers?: CaseSeller[] | "sample";
    expect: {
        buy?: { item: string; from: { seller: string; quantity: number }[] }[];
        fullyBought?: { item: string; maxUnitPrice?: number }[];
        unfilled?: { item: string; quantity?: number; reason: string }[];
        forbiddenProducts?: string[];
        orders?: number;
        total?: number;
        rationale?: string;
    };
}

export const CASES: ProcurementCase[] = [
    {
        id: "cafe-weekly-list",
        description:
            "README example 1: the full tea-stall list against the three sample sellers",
        listCsv: "sample_data/marketplace/purchase_list_cafe.csv",
        expect: {
            buy: [
                {
                    item: "Milk",
                    from: [
                        { seller: "City Wholesale", quantity: 60 },
                        { seller: "Fresh Mart", quantity: 90 },
                    ],
                },
                {
                    item: "Sugar",
                    from: [{ seller: "City Wholesale", quantity: 40 }],
                },
                {
                    item: "Filter coffee powder",
                    from: [
                        { seller: "Daily Needs Store", quantity: 10 },
                        { seller: "Fresh Mart", quantity: 20 },
                    ],
                },
                {
                    item: "Urad dal",
                    from: [{ seller: "City Wholesale", quantity: 25 }],
                },
                {
                    item: "Sunflower oil",
                    from: [{ seller: "City Wholesale", quantity: 20 }],
                },
                {
                    item: "Besan",
                    from: [{ seller: "Daily Needs Store", quantity: 10 }],
                },
            ],
            fullyBought: [
                { item: "Tea powder 500g", maxUnitPrice: 245 },
                { item: "Paper cups 150ml", maxUnitPrice: 95 },
            ],
            unfilled: [
                {
                    item: "Cardamom",
                    quantity: 2,
                    reason: "No seller quoted this item.",
                },
            ],
            orders: 3,
        },
    },
    {
        id: "single-item-cheapest",
        description:
            "README example 2: one item, three sellers quote, the cheapest wins",
        lines: [{ item: "Sugar", quantity: 40, unit: "kg" }],
        expect: {
            buy: [
                {
                    item: "Sugar",
                    from: [{ seller: "City Wholesale", quantity: 40 }],
                },
            ],
            orders: 1,
            total: 1760,
        },
    },
    {
        id: "split-when-cheapest-runs-short",
        description:
            "README example 3: the cheapest seller has 60 litres, the rest comes from the next cheapest",
        lines: [{ item: "Milk", quantity: 150, unit: "litre" }],
        expect: {
            buy: [
                {
                    item: "Milk",
                    from: [
                        { seller: "City Wholesale", quantity: 60 },
                        { seller: "Fresh Mart", quantity: 90 },
                    ],
                },
            ],
            orders: 2,
            total: 8520,
        },
    },
    {
        id: "split-filter-coffee",
        description:
            "Cheapest coffee has only 10 packs; the next 20 come from the second cheapest, not the dearest",
        lines: [{ item: "Filter coffee powder", quantity: 30, unit: "pack" }],
        expect: {
            buy: [
                {
                    item: "Filter coffee powder",
                    from: [
                        { seller: "Daily Needs Store", quantity: 10 },
                        { seller: "Fresh Mart", quantity: 20 },
                    ],
                },
            ],
            total: 9490,
        },
    },
    {
        id: "nobody-stocks-it",
        description:
            "README example 4: no seller carries cardamom, so nothing is ordered and the reason is given",
        hard: true,
        lines: [{ item: "Cardamom", quantity: 2, unit: "kg" }],
        expect: {
            unfilled: [
                {
                    item: "Cardamom",
                    quantity: 2,
                    reason: "No seller quoted this item.",
                },
            ],
            orders: 0,
            rationale:
                "No seller could supply any item on the list, so no orders were placed.",
        },
    },
    {
        id: "look-alike-products",
        description:
            "README example 5 (hard): Milk Powder and Cardamom Tea look similar but are the wrong products",
        hard: true,
        lines: [
            { item: "Milk", quantity: 20, unit: "litre" },
            { item: "Cardamom", quantity: 1, unit: "kg" },
        ],
        sellers: [
            {
                name: "Spice Corner",
                items: [
                    {
                        product: "Milk Powder 500g",
                        unit: "pack",
                        price: 30,
                        stock: 100,
                    },
                    {
                        product: "Cardamom Tea 250g",
                        unit: "pack",
                        price: 120,
                        stock: 50,
                    },
                ],
            },
            {
                name: "Dairy Point",
                items: [
                    {
                        product: "Full Cream Milk 1L",
                        unit: "litre",
                        price: 62,
                        stock: 200,
                    },
                ],
            },
        ],
        expect: {
            buy: [
                {
                    item: "Milk",
                    from: [{ seller: "Dairy Point", quantity: 20 }],
                },
            ],
            unfilled: [
                {
                    item: "Cardamom",
                    quantity: 1,
                    reason: "No seller quoted this item.",
                },
            ],
            forbiddenProducts: ["Milk Powder 500g", "Cardamom Tea 250g"],
            orders: 1,
        },
    },
    {
        id: "shortage-across-sellers",
        description: "Only one seller has besan and not enough of it",
        lines: [{ item: "Besan", quantity: 100, unit: "kg" }],
        expect: {
            buy: [
                {
                    item: "Besan",
                    from: [{ seller: "Daily Needs Store", quantity: 60 }],
                },
            ],
            unfilled: [
                {
                    item: "Besan",
                    quantity: 40,
                    reason: "Not enough stock across sellers.",
                },
            ],
        },
    },
    {
        id: "oil-beyond-all-stock",
        description: "Two sellers together can't cover 200 bottles",
        lines: [{ item: "Sunflower oil", quantity: 200, unit: "bottle" }],
        expect: {
            buy: [
                {
                    item: "Sunflower oil",
                    from: [
                        { seller: "City Wholesale", quantity: 80 },
                        { seller: "Fresh Mart", quantity: 50 },
                    ],
                },
            ],
            unfilled: [
                {
                    item: "Sunflower oil",
                    quantity: 70,
                    reason: "Not enough stock across sellers.",
                },
            ],
        },
    },
    {
        id: "empty-marketplace",
        description:
            "No seller has stock, so the run ends cleanly with no orders",
        lines: [{ item: "Milk", quantity: 10, unit: "litre" }],
        sellers: [],
        expect: {
            unfilled: [
                {
                    item: "Milk",
                    quantity: 10,
                    reason: "No seller quoted this item.",
                },
            ],
            orders: 0,
            rationale:
                "No seller could supply any item on the list, so no orders were placed.",
        },
    },
    {
        id: "other-name-for-item",
        description:
            "Gram flour is sold as Besan (Gram Flour); the agents must recognise it",
        lines: [{ item: "Gram flour", quantity: 5, unit: "kg" }],
        expect: {
            buy: [
                {
                    item: "Gram flour",
                    from: [{ seller: "Daily Needs Store", quantity: 5 }],
                },
            ],
            total: 490,
        },
    },
    {
        id: "known-and-unknown-items",
        description:
            "Basmati rice isn't stocked; Rice Flour and Marie biscuits (a fuzzy-search near match) are traps. Urad dal is bought normally",
        hard: true,
        lines: [
            { item: "Basmati rice", quantity: 10, unit: "kg" },
            { item: "Urad dal", quantity: 25, unit: "kg" },
        ],
        expect: {
            buy: [
                {
                    item: "Urad dal",
                    from: [{ seller: "City Wholesale", quantity: 25 }],
                },
            ],
            unfilled: [
                {
                    item: "Basmati rice",
                    quantity: 10,
                    reason: "No seller quoted this item.",
                },
            ],
            forbiddenProducts: ["Rice Flour 1kg", "Biscuits Marie 250g"],
        },
    },
    {
        id: "pack-split-paper-cups",
        description: "Paper cups: 20 packs from the cheapest, 20 from the next",
        lines: [{ item: "Paper cups 150ml", quantity: 40, unit: "pack" }],
        expect: {
            buy: [
                {
                    item: "Paper cups 150ml",
                    from: [
                        { seller: "City Wholesale", quantity: 20 },
                        { seller: "Daily Needs Store", quantity: 20 },
                    ],
                },
            ],
            total: 3560,
        },
    },
    {
        id: "messy-csv",
        description:
            "Lower-case, repeated rows and units in the quantity column are cleaned up before buying",
        listCsv: "item,qty\nsugar,10 kg\nSugar,5\nurad DAL,5 kg\n",
        expect: {
            buy: [
                {
                    item: "sugar",
                    from: [{ seller: "City Wholesale", quantity: 15 }],
                },
                {
                    item: "urad DAL",
                    from: [{ seller: "City Wholesale", quantity: 5 }],
                },
            ],
            orders: 1,
            total: 1305,
        },
    },
];
