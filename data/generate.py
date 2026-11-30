"""
generate.py: builds the synthetic "source system" data for InsightPilot.

WHAT THIS DOES (in Power BI terms)
    In a real project, Power BI connects to source systems: a sales database,
    a CRM, CSV exports from an ERP. We can't use real client data in Rise Up,
    so this script *invents* realistic data that looks like those sources:

        data/raw/customers.csv     <- like a CRM export
        data/raw/products.csv      <- like a product master / ERP export
        data/raw/orders.csv        <- like the sales system's order header table
        data/raw/order_items.csv   <- like the sales system's order line table
        data/raw/returns.csv       <- like the returns/refunds system

    It then loads them into one DuckDB database file: data/sales.duckdb.
    DuckDB is a tiny SQL database that lives in a single file, so there is no server to install.
    The agent will query that file.

WHY A "SEED"
    random.seed(42) makes the "random" numbers come out the SAME every time.
    That matters for evals: if the data changed on every run, the correct
    answers in our golden set would change too.

A PLANTED STORY (for demos and evals)
    In Q3 2026 (Jul to Sep), Furniture sales in the West region drop sharply.
    This gives us a realistic "why did revenue drop?" question with a known answer.

DATA QUALITY TRAPS (deliberate, because real sources have them)
    - Some orders are 'Cancelled'. They must be EXCLUDED from revenue.
    - Discounts are stored as an amount on each order line, not a percentage.
    - Returns live in a separate table and must be subtracted from revenue.
    The business glossary (model/metrics.yaml) tells the agent these rules,
    just like a DAX measure would encode them in Power BI.

RUN IT
    python data/generate.py
"""

import csv
import random
from datetime import date, timedelta
from pathlib import Path

import duckdb

# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------
SEED = 42
START = date(2025, 1, 1)
END = date(2026, 11, 30)          # data runs up to "yesterday" (end of Nov 2026)
N_CUSTOMERS = 1200
ORDERS_PER_DAY = 28               # average; seasonality changes it day by day

HERE = Path(__file__).parent      # .../insightpilot/data
RAW = HERE / "raw"                # where the CSV "exports" go
DB_PATH = HERE / "sales.duckdb"   # the database the agent queries

REGIONS = {                       # region -> cities (all synthetic choices)
    "North": ["Chandigarh", "Delhi", "Lucknow"],
    "South": ["Chennai", "Bengaluru", "Kochi"],
    "East": ["Kolkata", "Bhubaneswar", "Guwahati"],
    "West": ["Mumbai", "Pune", "Ahmedabad"],
}
SEGMENTS = ["Consumer", "Corporate", "Small Business"]
CHANNELS = ["Online", "Store", "Partner"]

# (category, subcategory, base list price in INR)
PRODUCT_CATALOG = [
    ("Electronics", "Laptops", 65000), ("Electronics", "Monitors", 14000),
    ("Electronics", "Headphones", 3500), ("Electronics", "Keyboards", 2200),
    ("Electronics", "Webcams", 4200),
    ("Furniture", "Office Chairs", 12000), ("Furniture", "Desks", 18000),
    ("Furniture", "Bookshelves", 7500), ("Furniture", "Filing Cabinets", 9000),
    ("Office Supplies", "Paper", 450), ("Office Supplies", "Pens", 180),
    ("Office Supplies", "Binders", 320), ("Office Supplies", "Staplers", 600),
    ("Apparel", "T-Shirts", 800), ("Apparel", "Jackets", 3200),
    ("Apparel", "Caps", 500),
]
RETURN_REASONS = ["Damaged", "Wrong item", "Not as described", "Changed mind"]


def daterange(start: date, end: date):
    """Yield every date from start to end (inclusive)."""
    d = start
    while d <= end:
        yield d
        d += timedelta(days=1)


def seasonality(d: date) -> float:
    """Busier in Nov/Dec (festive + year-end), quieter in Feb, slight growth in 2026."""
    month_factor = {1: 0.9, 2: 0.8, 3: 1.0, 4: 0.95, 5: 0.95, 6: 1.0,
                    7: 1.0, 8: 1.05, 9: 1.05, 10: 1.15, 11: 1.3, 12: 1.4}[d.month]
    year_factor = 1.12 if d.year == 2026 else 1.0
    weekend = 0.8 if d.weekday() >= 5 else 1.0
    return month_factor * year_factor * weekend


def write_csv(name: str, header: list[str], rows: list[tuple]) -> None:
    with open(RAW / f"{name}.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)


def main() -> None:
    rng = random.Random(SEED)     # our own random generator, seeded
    RAW.mkdir(exist_ok=True)

    # ---------------- customers (like a CRM export) ----------------
    customers = []
    for cid in range(1, N_CUSTOMERS + 1):
        region = rng.choice(list(REGIONS))
        customers.append((
            cid,
            f"Customer {cid:04d}",                     # synthetic names only
            rng.choices(SEGMENTS, weights=[6, 3, 2])[0],
            region,
            rng.choice(REGIONS[region]),
            START - timedelta(days=rng.randint(0, 900)),
        ))
    write_csv("customers",
              ["customer_id", "customer_name", "segment", "region", "city", "signup_date"],
              customers)

    # ---------------- products (like a product master) ----------------
    products = []
    pid = 1
    for category, sub, base in PRODUCT_CATALOG:
        for tier in ("Standard", "Pro"):               # 2 products per subcategory
            price = round(base * (1.0 if tier == "Standard" else 1.6), 2)
            cost = round(price * rng.uniform(0.55, 0.75), 2)   # margin 25 to 45%
            products.append((pid, f"{sub} {tier}", category, sub, cost, price))
            pid += 1
    write_csv("products",
              ["product_id", "product_name", "category", "subcategory", "unit_cost", "list_price"],
              products)

    # weights: cheap items are bought more often
    product_weights = [1 / (p[5] ** 0.45) for p in products]
    customer_region = {c[0]: c[3] for c in customers}

    # ---------------- orders + order_items + returns ----------------
    orders, items, returns = [], [], []
    order_id = item_id = return_id = 1
    for d in daterange(START, END):
        n_orders = max(0, int(rng.gauss(ORDERS_PER_DAY * seasonality(d), 4)))
        for _ in range(n_orders):
            cid = rng.randint(1, N_CUSTOMERS)
            region = customer_region[cid]
            status = "Cancelled" if rng.random() < 0.05 else "Completed"
            channel = rng.choices(CHANNELS, weights=[5, 3, 2])[0]

            # build 1 to 4 order lines
            lines = []
            for _ in range(rng.choices([1, 2, 3, 4], weights=[5, 3, 1.5, 0.5])[0]):
                p = rng.choices(products, weights=product_weights)[0]
                # PLANTED STORY: West Furniture slumps in Q3 2026 (skip 70% of those lines)
                if (p[2] == "Furniture" and region == "West"
                        and d.year == 2026 and 7 <= d.month <= 9
                        and rng.random() < 0.70):
                    continue
                qty = rng.choices([1, 2, 3, 5, 10], weights=[6, 3, 1.5, 0.7, 0.3])[0]
                unit_price = round(p[5] * rng.uniform(0.95, 1.05), 2)  # small price variation
                discount = 0.0
                if rng.random() < 0.25:                                 # 25% of lines discounted
                    discount = round(qty * unit_price * rng.choice([0.05, 0.10, 0.15]), 2)
                lines.append((p[0], qty, unit_price, discount))
            if not lines:
                continue

            orders.append((order_id, cid, d, channel, status))
            for (prod_id, qty, unit_price, discount) in lines:
                items.append((item_id, order_id, prod_id, qty, unit_price, discount))
                # about 4% of completed lines get returned (part or all of the quantity)
                if status == "Completed" and rng.random() < 0.04:
                    q_ret = rng.randint(1, qty)
                    refund = round((qty * unit_price - discount) * q_ret / qty, 2)
                    returns.append((return_id, item_id,
                                    min(d + timedelta(days=rng.randint(2, 30)), END),
                                    q_ret, refund, rng.choice(RETURN_REASONS)))
                    return_id += 1
                item_id += 1
            order_id += 1

    write_csv("orders", ["order_id", "customer_id", "order_date", "channel", "status"], orders)
    write_csv("order_items",
              ["order_item_id", "order_id", "product_id", "quantity", "unit_price", "discount_amount"],
              items)
    write_csv("returns",
              ["return_id", "order_item_id", "return_date", "quantity_returned", "refund_amount", "reason"],
              returns)

    # ---------------- load CSVs into DuckDB ----------------
    # Explicit column types = like setting data types in Power Query.
    if DB_PATH.exists():
        DB_PATH.unlink()                       # rebuild from scratch every time
    con = duckdb.connect(str(DB_PATH))
    ddl = {
        "customers": "customer_id INTEGER, customer_name VARCHAR, segment VARCHAR, "
                     "region VARCHAR, city VARCHAR, signup_date DATE",
        "products": "product_id INTEGER, product_name VARCHAR, category VARCHAR, "
                    "subcategory VARCHAR, unit_cost DECIMAL(12,2), list_price DECIMAL(12,2)",
        "orders": "order_id INTEGER, customer_id INTEGER, order_date DATE, "
                  "channel VARCHAR, status VARCHAR",
        "order_items": "order_item_id INTEGER, order_id INTEGER, product_id INTEGER, "
                       "quantity INTEGER, unit_price DECIMAL(12,2), discount_amount DECIMAL(12,2)",
        "returns": "return_id INTEGER, order_item_id INTEGER, return_date DATE, "
                   "quantity_returned INTEGER, refund_amount DECIMAL(12,2), reason VARCHAR",
    }
    for table, cols in ddl.items():
        con.execute(f"CREATE TABLE {table} ({cols})")
        con.execute(f"INSERT INTO {table} SELECT * FROM read_csv('{(RAW / (table + '.csv')).as_posix()}', header=true)")

    # ---------------- quick summary ----------------
    print(f"Created {DB_PATH}")
    for table in ddl:
        n = con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        print(f"  {table:<12} {n:>8,} rows")
    con.close()


if __name__ == "__main__":
    main()
