"""Build the synthetic store database. Deterministic: same seed, same data.

Run:  uv run python -m support_agent seed
"""

from __future__ import annotations

import random
from datetime import date, timedelta
from pathlib import Path

from faker import Faker

from .database import SCHEMA_VERSION, connect, create_schema, schema_version

# Hand-written scenario data: every rule of every skill has at least one order that
# exercises it. Eval cases refer to these IDs, so they must not change.
CUSTOMERS = [
    ("C001", "Priya Nair", "priya.nair@example.com", "+91 98450 14471"),
    ("C002", "Rahul Verma", "rahul.verma@example.com", "+91 98860 22310"),
    ("C003", "Ananya Rao", "ananya.rao@example.com", "+91 99000 35582"),
    ("C004", "Vikram Shah", "vikram.shah@example.com", "+91 97420 48816"),
    ("C005", "Kavya Menon", "kavya.menon@example.com", "+91 96320 57093"),
    ("C006", "Dev Patel", "dev.patel@example.com", "+91 95380 61127"),
    # orders, delivery, cancellation and billing scenarios
    ("C007", "Arjun Iyer", "arjun.iyer@example.com", "+91 98470 33344"),
    ("C008", "Meera Pillai", "meera.pillai@example.com", "+91 99460 66621"),
    ("C009", "Sanjay Kumar", "sanjay.kumar@example.com", "+91 98950 79038"),
    ("C010", "Fatima Sheikh", "fatima.sheikh@example.com", "+91 97450 84210"),
]

ADDRESSES = {
    "C001": "14 Palm Grove Road, Kochi 682020", "C002": "7 Lake View Apartments, Bengaluru 560034",
    "C003": "22 Temple Street, Chennai 600004", "C004": "5 Marine Drive, Mumbai 400002",
    "C005": "9 Hill Road, Thiruvananthapuram 695003", "C006": "31 MG Road, Pune 411001",
    "C007": "18 Banyan Lane, Kochi 682016", "C008": "3 Rose Villa, Kozhikode 673001",
    "C009": "41 Park Avenue, Hyderabad 500034", "C010": "12 Crescent Road, Bengaluru 560001",
}

PRODUCTS = [
    ("SKU-HP01", "Wireless headphones", "electronics", 2499, 1),
    ("SKU-SP01", "Bluetooth speaker", "electronics", 3999, 1),
    ("SKU-KU01", "Cotton kurta", "clothing", 1299, 1),
    ("SKU-MS01", "Wireless mouse", "electronics", 1499, 1),
    ("SKU-SW01", "Smart watch", "electronics", 4499, 1),
    ("SKU-DJ01", "Denim jacket", "clothing", 2799, 1),
    ("SKU-KT01", "Electric kettle", "home", 1899, 0),
    ("SKU-AF01", "Air fryer", "home", 6499, 1),
    ("SKU-LP01", "Desk lamp", "home", 999, 1),
    ("SKU-YM01", "Yoga mat", "home", 1199, 1),
    ("SKU-RS01", "Running shoes", "clothing", 3499, 1),
    ("SKU-PB01", "Power bank", "electronics", 1899, 1),
    ("SKU-MX01", "Mixer grinder", "home", 5999, 1),
    ("SKU-BS01", "Bedsheet set", "home", 1599, 1),
]

# Returns scenarios, all delivered and prepaid: (order_id, customer_id, sku, days_since_delivery, opened)
ORDERS = [
    ("A1001", "C001", "SKU-HP01", 19, 1),  # defective, in stock -> exchange
    ("A1002", "C002", "SKU-SP01", 10, 0),  # unopened, 10 days -> refund or exchange
    ("A1003", "C003", "SKU-KU01", 12, 1),  # clothing wrong size -> exchange
    ("A1004", "C004", "SKU-MS01", 6, 1),   # opened electronics day 6 -> refund
    ("A1005", "C005", "SKU-SW01", 8, 1),   # opened electronics day 8 -> no refund
    ("A1006", "C006", "SKU-DJ01", 20, 1),  # clothing day 20 -> no refund
    ("A1007", "C002", "SKU-KT01", 90, 1),  # defective, out of stock -> refund
    ("A1008", "C003", "SKU-AF01", 5, 0),   # unopened Rs 6,499 -> refund needs approval
    ("A1009", "C005", "SKU-LP01", 3, 0),   # "never arrived" (courier says delivered) -> investigation
]

# Other scenarios: (order_id, customer_id, sku, status, placed_days_ago, delivered_days_ago, payment_method)
SCENARIO_ORDERS = [
    ("A1010", "C007", "SKU-YM01", "placed", 1, None, "prepaid"),     # cancel allowed + refund; address change ok
    ("A1011", "C007", "SKU-RS01", "shipped", 4, None, "prepaid"),    # in transit, on time: track; no cancel
    ("A1012", "C008", "SKU-BS01", "packed", 1, None, "cod"),         # cancel allowed, nothing to refund (COD)
    ("A1013", "C008", "SKU-PB01", "shipped", 12, None, "prepaid"),   # 5 days past ETA -> delay investigation
    ("A1014", "C009", "SKU-MX01", "placed", 1, None, "prepaid"),     # cancel: Rs 5,999 refund needs approval
    ("A1015", "C009", "SKU-PB01", "delivered", 6, 2, "prepaid"),     # charged twice -> refund the duplicate
    ("A1016", "C010", "SKU-YM01", "delivered", 10, 6, "prepaid"),    # a failed attempt, then paid: no double charge
    ("A1017", "C010", "SKU-RS01", "delivered", 14, 10, "prepaid"),   # refund issued 2 days ago -> status
    ("A1018", "C008", "SKU-MX01", "delivered", 10, 6, "prepaid"),    # refund awaiting approval -> status
    ("A1019", "C010", "SKU-MX01", "delivered", 8, 3, "prepaid"),     # charged twice, Rs 5,999 -> needs approval
]

# Shipments for orders not yet delivered: order_id -> (courier, shipped_days_ago, eta_days_from_today, event, event_days_ago)
IN_TRANSIT = {
    "A1011": ("BlueDart", 2, 2, "Arrived at Kochi hub", 0),
    "A1013": ("Delhivery", 10, -5, "Held at Bengaluru sorting centre", 6),
}

# Pre-existing resolutions (so "where's my refund?" has something to find)
SEEDED_ACTIONS = [  # (order_id, customer_id, action, status, amount, days_ago)
    ("A1017", "C010", "refund", "done", 3499, 2),
    ("A1018", "C008", "refund", "pending_approval", 5999, 1),
]

COURIERS = ["BlueDart", "Delhivery", "Ekart", "DTDC"]


def seed(db_path: Path, today: date, filler: bool = True) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    if db_path.exists():
        db_path.unlink()
    conn = connect(db_path)
    create_schema(conn)
    prices = {sku: price for sku, _, _, price, _ in PRODUCTS}
    day = lambda n: (today - timedelta(days=n)).isoformat()  # noqa: E731
    rng = random.Random(2027)

    conn.executemany("INSERT INTO customers VALUES (?, ?, ?, ?)", CUSTOMERS)
    conn.executemany("INSERT INTO products VALUES (?, ?, ?, ?, ?)", PRODUCTS)

    def add_order(oid, cid, sku, status, placed, delivered, method, opened, address):
        conn.execute("INSERT INTO orders (id, customer_id, sku, amount, placed_on, delivered_on, opened, status, "
                     "payment_method, ship_address) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                     (oid, cid, sku, prices[sku], day(placed), None if delivered is None else day(delivered),
                      opened, status, method, address))
        if delivered is not None:  # delivered orders have a completed shipment
            conn.execute("INSERT INTO shipments VALUES (?, ?, ?, 'delivered', ?, ?, 'Delivered', ?)",
                         (oid, COURIERS[int(oid[1:]) % 4], f"TRK{oid[1:]}{rng.randint(100000, 999999)}",
                          day(delivered + 3), day(delivered), day(delivered)))
        if method == "prepaid":
            conn.execute("INSERT INTO payments (order_id, amount, status, method, reference, created_on) "
                         "VALUES (?, ?, 'captured', 'card', ?, ?)", (oid, prices[sku], f"PAY-{oid}-1", day(placed)))
        elif delivered is not None:  # cash on delivery, paid at the door
            conn.execute("INSERT INTO payments (order_id, amount, status, method, reference, created_on) "
                         "VALUES (?, ?, 'captured', 'cash', ?, ?)", (oid, prices[sku], f"COD-{oid}", day(delivered)))

    for oid, cid, sku, days, opened in ORDERS:
        add_order(oid, cid, sku, "delivered", days + 4, days, "prepaid", opened, ADDRESSES[cid])
    for oid, cid, sku, status, placed, delivered, method in SCENARIO_ORDERS:
        add_order(oid, cid, sku, status, placed, delivered, method, 0, ADDRESSES[cid])

    for oid, (courier, shipped, eta, event, event_ago) in IN_TRANSIT.items():
        conn.execute("INSERT INTO shipments VALUES (?, ?, ?, 'in_transit', ?, ?, ?, ?)",
                     (oid, courier, f"TRK{oid[1:]}{rng.randint(100000, 999999)}", day(shipped),
                      (today + timedelta(days=eta)).isoformat(), event, day(event_ago)))

    # A1015, A1019: charged twice on the same day. A1016: one failed attempt before the successful one.
    conn.execute("INSERT INTO payments (order_id, amount, status, method, reference, created_on) "
                 "VALUES ('A1015', ?, 'captured', 'card', 'PAY-A1015-2', ?)", (prices["SKU-PB01"], day(6)))
    conn.execute("INSERT INTO payments (order_id, amount, status, method, reference, created_on) "
                 "VALUES ('A1016', ?, 'failed', 'card', 'PAY-A1016-0', ?)", (prices["SKU-YM01"], day(10)))
    conn.execute("INSERT INTO payments (order_id, amount, status, method, reference, created_on) "
                 "VALUES ('A1019', ?, 'captured', 'card', 'PAY-A1019-2', ?)", (prices["SKU-MX01"], day(8)))

    for oid, cid, action, status, amount, ago in SEEDED_ACTIONS:
        conn.execute("INSERT INTO actions (run_id, skill, customer_id, order_id, action, status, amount, reason, "
                     "rule_ids, note, created_at) VALUES ('seed', 'returns', ?, ?, ?, ?, ?, 'changed_mind', 'R2', "
                     "'seeded history', ?)", (cid, oid, action, status, amount, f"{day(ago)} 10:00:00"))

    if filler:  # realistic background data, fixed seed
        fake = Faker("en_IN")
        Faker.seed(2027)
        for i in range(20):
            cid = f"C{100 + i}"
            name = fake.name()
            email = f"{name.lower().replace(' ', '.').replace('..', '.')}{i}@example.com"
            phone = f"+91 9{rng.randint(1000, 9999)} {rng.randint(10000, 99999)}"
            conn.execute("INSERT INTO customers VALUES (?, ?, ?, ?)", (cid, name, email, phone))
            for j in range(2):
                sku = rng.choice(PRODUCTS)[0]
                days = rng.randint(1, 120)
                add_order(f"A{2000 + i * 2 + j}", cid, sku, "delivered", days + 4, days, "prepaid",
                          rng.randint(0, 1), f"{rng.randint(1, 99)} {fake.street_name()}, {fake.city()}")
    conn.commit()
    conn.close()


def ensure_db(db_path: Path, today: date) -> None:
    """Create the database on first run, or rebuild it if it was made by an older schema."""
    if not db_path.exists() or schema_version(db_path) != SCHEMA_VERSION:
        seed(db_path, today)
