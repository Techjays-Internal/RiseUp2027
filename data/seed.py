"""
Build the mock shop database: data/shop.db

Run from the repo root:   python data/seed.py

The database is deleted and rebuilt on every run, and every date is relative
to today, so the data never goes stale. The random noise uses a fixed seed,
so two runs on the same day produce identical data (the evals rely on this).

PLANTED SITUATIONS (the agent is expected to find these)
---------------------------------------------------------
ORDERING
  Milk    40 in stock, sells ~20/day  -> ~2 days left. Lead time 1 day.
          MUST be ordered.
  Rice    70 kg in stock, sells ~10/day -> ~7 days left. Lead time 5 days.
          MUST be ordered (only ~2 days of buffer after the lead time).
  Sugar   9 kg in stock. Normal demand ~1.5 kg/day, but the last 7 days
          show ~3 kg/day ONLY because of promo #7 (20% off).
          The agent must NOT treat the spike as real demand.
          Usual supplier SweetSource ("A") is OUT OF STOCK.
          BulkBazaar ("B") delivers in 4 days at ~8% higher price.
  Pasta   60 packs, sells ~1/day. Control case: NO action needed.

WASTE
  Yogurt batch #12   30 cups expiring in 2 days, sells ~4/day. The expiry
                     date is the last selling day, so 3 selling days are left
                     -> ~18 cups will be wasted. SHOULD get a discount promo.
                     Past promos #3 and #5 (30% off) roughly tripled sales.
  Bread batch #4     25 loaves expiring tomorrow, sells ~30/day
                     -> sells out on its own. Must NOT be discounted.
  Bananas batch #8   20 kg expiring in 2 days, sells ~12/day
                     -> also sells out on its own (a second "do nothing" case).

Everything else has comfortable stock and no expiry problem.
"""

import random
import sqlite3
from datetime import date, timedelta
from pathlib import Path

DB_PATH = Path(__file__).parent / "shop.db"
SALES_DAYS = 35  # sales history covers the 35 days before today

# id, name, category, unit, unit_cost, unit_price, shelf_life_days
PRODUCTS = [
    (1, "Milk", "Dairy", "carton", 0.90, 1.40, 7),
    (2, "Bread", "Bakery", "loaf", 0.80, 1.50, 3),
    (3, "Yogurt", "Dairy", "cup", 0.50, 0.90, 14),
    (4, "Rice", "Grains", "kg", 1.10, 1.80, 365),
    (5, "Sugar", "Pantry", "kg", 1.00, 1.60, 365),
    (6, "Pasta", "Pantry", "pack", 0.70, 1.30, 365),
    (7, "Eggs", "Dairy", "dozen", 1.80, 2.80, 21),
    (8, "Cheese", "Dairy", "block", 2.50, 4.00, 30),
    (9, "Butter", "Dairy", "pack", 1.60, 2.60, 45),
    (10, "Bananas", "Produce", "kg", 0.60, 1.10, 6),
    (11, "Tomatoes", "Produce", "kg", 1.20, 2.00, 7),
    (12, "Apples", "Produce", "kg", 1.40, 2.30, 21),
    (13, "Flour", "Pantry", "kg", 0.60, 1.10, 180),
    (14, "Cooking Oil", "Pantry", "bottle", 2.20, 3.50, 365),
    (15, "Coffee", "Beverages", "jar", 3.50, 5.50, 365),
]

# product_id: (qty in stock, reorder_level)
STOCK = {
    1: (40, 60),    # Milk   <- planted: ~2 days left
    2: (85, 40),    # Bread  (= batch 4 + batch 5)
    3: (50, 15),    # Yogurt (= batch 7 + batch 12)
    4: (70, 80),    # Rice   <- planted: ~7 days left, lead time 5
    5: (9, 12),     # Sugar  <- planted: ~6 days left at the REAL rate
    6: (60, 15),    # Pasta  <- planted: plenty, slow
    7: (96, 30),
    8: (45, 12),
    9: (60, 15),
    10: (68, 30),   # Bananas (= batch 8 + batch 10)
    11: (36, 15),
    12: (84, 25),
    13: (50, 15),
    14: (40, 10),
    15: (35, 10),
}

# batch id, product_id, qty, days until expiry (0 = today, 1 = tomorrow)
# Only perishable products have batches. Batch qtys add up to the stock qty.
BATCHES = [
    (1, 1, 40, 5),     # Milk
    (2, 8, 45, 20),    # Cheese
    (3, 9, 60, 30),    # Butter
    (4, 2, 25, 1),     # Bread   <- planted: expires tomorrow, will sell out
    (5, 2, 60, 3),     # Bread
    (6, 7, 96, 12),    # Eggs
    (7, 3, 20, 9),     # Yogurt
    (8, 10, 20, 2),    # Bananas <- expires in 2 days, will sell out
    (9, 11, 36, 6),    # Tomatoes
    (10, 10, 48, 6),   # Bananas
    (11, 12, 84, 14),  # Apples
    (12, 3, 30, 2),    # Yogurt  <- planted: waste risk
]

# promo id, product_id, start (days ago), end (days ago), discount_pct
# Promos 1 and 2 are older than the sales history; they are just background.
PROMOS = [
    (1, 15, 60, 54, 10),  # Coffee
    (2, 8, 45, 40, 15),   # Cheese
    (3, 3, 28, 25, 30),   # Yogurt <- past promo: sales roughly tripled
    (4, 12, 22, 20, 20),  # Apples
    (5, 3, 15, 13, 30),   # Yogurt <- past promo: sales roughly tripled
    (6, 7, 12, 10, 10),   # Eggs
    (7, 5, 7, 1, 20),     # Sugar  <- planted: the last 7 days are a promo spike
]

# product_id: (normal units per day, random +/- noise)
DAILY_SALES = {
    1: (20, 3), 2: (30, 4), 3: (4, 1), 4: (10, 2), 6: (1, 1),
    7: (8, 2), 8: (3, 1), 9: (4, 1), 10: (12, 2), 11: (6, 1),
    12: (7, 2), 13: (3, 1), 14: (2, 1), 15: (2, 1),
    # Sugar (5) is handled separately so its averages are exact.
}

# How much a promo multiplies normal sales, per promo id.
PROMO_MULTIPLIER = {3: 3.0, 4: 1.5, 5: 3.0, 6: 1.3}

SCHEMA = """
CREATE TABLE products (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE, category TEXT, unit TEXT,
    unit_cost REAL, unit_price REAL, shelf_life_days INTEGER
);
CREATE TABLE stock (
    product_id INTEGER PRIMARY KEY REFERENCES products(id),
    qty INTEGER NOT NULL, reorder_level INTEGER NOT NULL
);
CREATE TABLE batches (
    id INTEGER PRIMARY KEY, product_id INTEGER REFERENCES products(id),
    qty INTEGER NOT NULL, expiry_date TEXT NOT NULL
);
CREATE TABLE promos (
    id INTEGER PRIMARY KEY, product_id INTEGER REFERENCES products(id),
    start_date TEXT NOT NULL, end_date TEXT NOT NULL, discount_pct INTEGER NOT NULL
);
CREATE TABLE sales (
    date TEXT NOT NULL, product_id INTEGER REFERENCES products(id),
    qty INTEGER NOT NULL, promo_id INTEGER REFERENCES promos(id)
);
-- Purchase orders the manager has approved. They start empty: an order is
-- added when a proposal is approved, and closed when it is marked delivered
-- or cancelled. status is on_order, delivered or cancelled.
CREATE TABLE orders (
    id INTEGER PRIMARY KEY, supplier TEXT NOT NULL, status TEXT NOT NULL,
    approved_at TEXT NOT NULL, expected_delivery_date TEXT NOT NULL,
    closed_at TEXT, total_cost REAL
);
CREATE TABLE order_lines (
    order_id INTEGER REFERENCES orders(id), product_id INTEGER REFERENCES products(id),
    qty INTEGER NOT NULL, unit_price REAL
);
"""


def build_sales(today: date, rng: random.Random) -> list[tuple]:
    """One row per product per day for the last SALES_DAYS days."""
    # (product_id, days_ago) -> promo id, for promos inside the sales window
    promo_on = {}
    for promo_id, product_id, start_ago, end_ago, _pct in PROMOS:
        for days_ago in range(end_ago, start_ago + 1):
            promo_on[(product_id, days_ago)] = promo_id

    rows = []
    for days_ago in range(SALES_DAYS, 0, -1):
        day = (today - timedelta(days=days_ago)).isoformat()

        for product_id, (base, noise) in DAILY_SALES.items():
            promo_id = promo_on.get((product_id, days_ago))
            qty = base + rng.randint(-noise, noise)
            if promo_id:
                qty = round(qty * PROMO_MULTIPLIER[promo_id])
            rows.append((day, product_id, max(qty, 0), promo_id))

        # Sugar: fixed pattern, no randomness. Normal days alternate 1, 2
        # (avg 1.5 kg/day). Promo #7 days sell 3 kg/day on average.
        sugar_promo = promo_on.get((5, days_ago))
        if sugar_promo:
            qty = [3, 3, 4, 2, 3, 3, 3][days_ago - 1]
        else:
            qty = 1 + days_ago % 2
        rows.append((day, 5, qty, sugar_promo))
    return rows


def seed(db_path: Path = DB_PATH, today: date | None = None) -> Path:
    """Delete and rebuild the database. Returns the path to it."""
    today = today or date.today()
    rng = random.Random(42)  # fixed seed -> repeatable data

    db_path = Path(db_path)
    if db_path.exists():
        db_path.unlink()

    conn = sqlite3.connect(db_path)
    conn.executescript(SCHEMA)
    conn.executemany("INSERT INTO products VALUES (?,?,?,?,?,?,?)", PRODUCTS)
    conn.executemany(
        "INSERT INTO stock VALUES (?,?,?)",
        [(pid, qty, level) for pid, (qty, level) in STOCK.items()],
    )
    conn.executemany(
        "INSERT INTO batches VALUES (?,?,?,?)",
        [(bid, pid, qty, (today + timedelta(days=d)).isoformat())
         for bid, pid, qty, d in BATCHES],
    )
    conn.executemany(
        "INSERT INTO promos VALUES (?,?,?,?,?)",
        [(promo_id, pid,
          (today - timedelta(days=start)).isoformat(),
          (today - timedelta(days=end)).isoformat(), pct)
         for promo_id, pid, start, end, pct in PROMOS],
    )
    conn.executemany("INSERT INTO sales VALUES (?,?,?,?)", build_sales(today, rng))
    conn.commit()
    conn.close()
    return db_path


def print_summary(db_path: Path = DB_PATH) -> None:
    """Print a check of the planted situations, straight from the database."""
    conn = sqlite3.connect(db_path)
    print(f"Seeded {db_path}")
    for table in ("products", "stock", "batches", "promos", "sales"):
        count = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        print(f"  {table:<9}{count:>5} rows")

    print("\nPlanted items (stock vs. average daily sales):")
    print(f"  {'item':<8}{'stock':>6}{'normal/day':>12}{'promo/day':>11}{'days left':>11}")
    query = """
        SELECT p.name, s.qty,
               AVG(CASE WHEN sa.promo_id IS NULL THEN sa.qty END),
               AVG(CASE WHEN sa.promo_id IS NOT NULL THEN sa.qty END)
        FROM products p
        JOIN stock s ON s.product_id = p.id
        JOIN sales sa ON sa.product_id = p.id
        WHERE p.name IN ('Milk', 'Rice', 'Sugar', 'Pasta', 'Yogurt', 'Bread')
        GROUP BY p.id ORDER BY p.id
    """
    for name, qty, normal, promo in conn.execute(query):
        promo_text = f"{promo:.1f}" if promo else "-"
        print(f"  {name:<8}{qty:>6}{normal:>12.1f}{promo_text:>11}{qty / normal:>11.1f}")
    conn.close()


if __name__ == "__main__":
    seed()
    print_summary()
