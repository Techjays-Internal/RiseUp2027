"""
The agent's tools.

These are plain Python functions (no LangChain import here). agent.py wraps
them as LangChain tools; the raw loop calls two of them directly.

Rules every tool follows:
  * The docstring is what the model reads, so it says when to use the tool.
  * All arithmetic happens here, not in the model.
  * Results are small dicts/lists.
  * Tools never raise to the model: they return {"error": "..."} instead.
  * The shop database is opened READ-ONLY. The only things tools write are
    draft JSON files in drafts/.
  * One exception, and only after a human click: when the manager APPROVES a
    promo, save_draft() adds it to the promos table. The model cannot do this.

The two draft tools are split in two so that a human can be asked in between:
    build_*_draft()  checks the request and works out the numbers (writes nothing)
    save_draft()     writes the file, as a draft, approved or rejected
agent.py puts the "ask the manager" pause between those two steps.
"""

import difflib
import functools
import json
import sqlite3
import threading
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import TypedDict

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "data" / "shop.db"
SUPPLIERS_PATH = ROOT / "data" / "suppliers.json"
DRAFTS_DIR = ROOT / "drafts"

MAX_QUERY_ROWS = 50


# ---------------------------------------------------------------- helpers

def _connect() -> sqlite3.Connection:
    """Open the shop database read-only (mode=ro), so no tool can change it."""
    if not DB_PATH.exists():
        raise FileNotFoundError("data/shop.db not found. Run: python data/seed.py")
    conn = sqlite3.connect(DB_PATH.as_uri() + "?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    _open_connections().append(conn)  # safe_tool closes it when the tool returns
    return conn


# Connections opened by the tool running on this thread. Tools can run in
# parallel on several threads, so each thread keeps its own list.
_thread_state = threading.local()


def _open_connections() -> list:
    if not hasattr(_thread_state, "connections"):
        _thread_state.connections = []
    return _thread_state.connections


def safe_tool(func):
    """Turn any unexpected exception into an {"error": ...} result, and close
    the database connection afterwards. (On Windows an open connection locks
    the file, which would stop data/seed.py from rebuilding it.)"""
    @functools.wraps(func)  # keeps the name, docstring and type hints
    def wrapper(*args, **kwargs):
        try:
            return func(*args, **kwargs)
        except Exception as exc:
            return {"error": f"{type(exc).__name__}: {exc}"}
        finally:
            connections = _open_connections()
            while connections:
                connections.pop().close()
    return wrapper


def _find_product(conn, item: str):
    """Return (product_row, None) or (None, error_dict with suggestions)."""
    name = str(item or "").strip()
    row = conn.execute(
        "SELECT * FROM products WHERE lower(name) = lower(?)", (name,)
    ).fetchone()
    if row:
        return row, None
    names = [r["name"] for r in conn.execute("SELECT name FROM products ORDER BY name")]
    lowered = {n.lower(): n for n in names}
    close = difflib.get_close_matches(name.lower(), list(lowered), n=3, cutoff=0.5)
    suggestions = [lowered[c] for c in close]
    hint = f" Did you mean: {', '.join(suggestions)}?" if suggestions else ""
    return None, {
        "error": f"Unknown item '{name}'.{hint}",
        "suggestions": suggestions,
        "known_items": names,
    }


def _sales_stats(conn, product_id: int, days: int) -> dict:
    """Average daily sales over the last `days` days, split by promo / non-promo."""
    since = (date.today() - timedelta(days=days)).isoformat()
    row = conn.execute(
        """SELECT COUNT(*) AS days,
                  AVG(qty) AS avg_all,
                  AVG(CASE WHEN promo_id IS NULL THEN qty END) AS avg_normal,
                  AVG(CASE WHEN promo_id IS NOT NULL THEN qty END) AS avg_promo,
                  SUM(promo_id IS NOT NULL) AS promo_days
           FROM sales WHERE product_id = ? AND date >= ?""",
        (product_id, since),
    ).fetchone()
    # If every day in the window was a promo day, fall back to the overall average.
    normal = row["avg_normal"] if row["avg_normal"] is not None else (row["avg_all"] or 0)
    return {
        "days": row["days"],
        "avg_all": round(row["avg_all"] or 0, 2),
        "avg_normal": round(normal, 2),
        "avg_promo": round(row["avg_promo"], 2) if row["avg_promo"] is not None else None,
        "promo_days": row["promo_days"] or 0,
    }


def _past_promos(conn, product_id: int, avg_normal: float) -> list[dict]:
    """What past promos did to this product's sales (multiplier vs. normal days)."""
    rows = conn.execute(
        """SELECT p.id, p.discount_pct, p.start_date, p.end_date, AVG(s.qty) AS avg_qty
           FROM promos p JOIN sales s ON s.promo_id = p.id
           WHERE p.product_id = ? GROUP BY p.id ORDER BY p.id""",
        (product_id,),
    ).fetchall()
    return [
        {
            "promo_id": r["id"],
            "discount_pct": r["discount_pct"],
            "start_date": r["start_date"],
            "end_date": r["end_date"],
            "avg_per_day_during_promo": round(r["avg_qty"], 1),
            "sales_multiplier": round(r["avg_qty"] / avg_normal, 1) if avg_normal else None,
        }
        for r in rows
    ]


def _load_suppliers() -> dict:
    return json.loads(SUPPLIERS_PATH.read_text(encoding="utf-8"))


def _batch_outlook(conn) -> list[dict]:
    """For every unexpired batch: will it sell before it expires?

    Oldest batches sell first (FIFO), so a later batch of the same product only
    starts selling after the earlier ones are gone.
    """
    today = date.today()
    rows = conn.execute(
        """SELECT b.id, b.product_id, b.qty, b.expiry_date, p.name, p.unit
           FROM batches b JOIN products p ON p.id = b.product_id
           WHERE b.expiry_date >= ? ORDER BY b.product_id, b.expiry_date, b.id""",
        (today.isoformat(),),
    ).fetchall()

    result = []
    sold_from_earlier = {}  # product_id -> units already assigned to older batches
    for r in rows:
        avg = _sales_stats(conn, r["product_id"], 28)["avg_normal"]
        days_left = (date.fromisoformat(r["expiry_date"]) - today).days
        # The expiry date is the LAST day a batch can be sold, so it counts as
        # a selling day: a batch expiring tomorrow has 2 selling days left.
        selling_days = days_left + 1
        capacity = avg * selling_days - sold_from_earlier.get(r["product_id"], 0)
        will_sell = min(r["qty"], max(capacity, 0))
        sold_from_earlier[r["product_id"]] = sold_from_earlier.get(r["product_id"], 0) + will_sell
        unsold = round(r["qty"] - will_sell)
        result.append({
            "batch_id": r["id"],
            "product_id": r["product_id"],
            "item": r["name"],
            "unit": r["unit"],
            "qty": r["qty"],
            "expiry_date": r["expiry_date"],
            "days_until_expiry": days_left,
            "selling_days_left": selling_days,
            "avg_daily_sales": avg,
            "expected_to_sell_before_expiry": round(will_sell),
            "expected_unsold": unsold,
            "waste_risk": unsold > 0,
        })
    return result


def _write_draft(kind: str, payload: dict) -> str:
    """Write a draft JSON file and return its path relative to the repo root."""
    DRAFTS_DIR.mkdir(exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")  # microseconds avoid clashes
    path = DRAFTS_DIR / f"{kind}_{stamp}.json"
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return path.relative_to(ROOT).as_posix()


# ------------------------------------------------------------------ tools

@safe_tool
def get_stock(item: str | None = None) -> dict:
    """Current stock levels. Call with no item to see ALL products at once
    (best first step for "what is low" or "what should I order").

    For each product returns: qty, unit, reorder_level, below_reorder_level,
    avg_daily_sales (promo days already excluded), days_of_stock_left
    (qty / avg_daily_sales) and shelf_life_days.
    """
    conn = _connect()
    if item:
        product, error = _find_product(conn, item)
        if error:
            return error
        products = [product]
    else:
        products = conn.execute("SELECT * FROM products ORDER BY id").fetchall()

    items = []
    for p in products:
        stock = conn.execute("SELECT * FROM stock WHERE product_id = ?", (p["id"],)).fetchone()
        avg = _sales_stats(conn, p["id"], 28)["avg_normal"]
        items.append({
            "item": p["name"],
            "qty": stock["qty"],
            "unit": p["unit"],
            "reorder_level": stock["reorder_level"],
            "below_reorder_level": stock["qty"] <= stock["reorder_level"],
            "avg_daily_sales": avg,
            "days_of_stock_left": round(stock["qty"] / avg, 1) if avg else None,
            "shelf_life_days": p["shelf_life_days"],
        })
    return {"as_of": date.today().isoformat(), "items": items}


@safe_tool
def get_sales(item: str, days: int = 28) -> dict:
    """Daily sales history for one item over the last `days` days (max 35).

    Each row has date, qty and promo_id (null on normal days). The summary gives
    the average per day on normal days and on promo days separately, plus what
    each past promo did to sales. Use avg_per_day_normal as the real demand:
    promo days are temporary spikes.
    """
    conn = _connect()
    product, error = _find_product(conn, item)
    if error:
        return error
    days = max(1, min(int(days), 35))
    since = (date.today() - timedelta(days=days)).isoformat()
    rows = conn.execute(
        "SELECT date, qty, promo_id FROM sales WHERE product_id = ? AND date >= ? ORDER BY date",
        (product["id"], since),
    ).fetchall()
    stats = _sales_stats(conn, product["id"], days)
    summary = {
        "days_covered": stats["days"],
        "avg_per_day_normal": stats["avg_normal"],
        "avg_per_day_promo": stats["avg_promo"],
        "avg_per_day_all": stats["avg_all"],
        "promo_days": stats["promo_days"],
        "past_promos": _past_promos(conn, product["id"], stats["avg_normal"]),
    }
    if stats["promo_days"]:
        summary["note"] = (
            f"{stats['promo_days']} of {stats['days']} days were promo days. "
            "Use avg_per_day_normal for real demand."
        )
    return {
        "item": product["name"],
        "unit": product["unit"],
        "summary": summary,
        "daily": [{"date": r["date"], "qty": r["qty"], "promo_id": r["promo_id"]} for r in rows],
    }


@safe_tool
def get_expiring_batches(within_days: int = 3) -> dict:
    """Batches that expire within `within_days` days, and whether each will sell in time.

    For each batch: batch_id, item, qty, expiry_date, days_until_expiry,
    selling_days_left (today through the expiry date, which is the last day
    it can be sold), avg_daily_sales (promo days excluded), expected_to_sell_before_expiry,
    expected_unsold and waste_risk. waste_risk=true means some units will NOT
    sell before expiry at the normal rate; those batches also list past_promos
    (discount_pct and the sales_multiplier it produced). waste_risk=false means
    the batch sells out on its own and needs no discount. active_promo is
    present when the item already has a discount running today: do not
    propose another one for it.
    """
    conn = _connect()
    within_days = max(0, int(within_days))
    batches = [b for b in _batch_outlook(conn) if b["days_until_expiry"] <= within_days]
    for b in batches:
        product_id = b.pop("product_id")
        running = _active_promo(conn, product_id)
        if running:
            b["active_promo"] = running  # already discounted: do not propose another
        if b["waste_risk"]:
            b["past_promos"] = _past_promos(conn, product_id, b["avg_daily_sales"])
    return {"as_of": date.today().isoformat(), "within_days": within_days, "batches": batches}


@safe_tool
def forecast_demand(item: str, days: int) -> dict:
    """Expected units sold over the next `days` days, using the normal
    (non-promo) daily average, compared with current stock.

    Returns expected_units, current_stock and shortfall (units missing if
    nothing is ordered; 0 if stock is enough). Use it to size an order:
    call it with days = supplier lead time + days of cover you want.
    """
    conn = _connect()
    product, error = _find_product(conn, item)
    if error:
        return error
    days = int(days)
    if days < 1:
        return {"error": "days must be 1 or more."}
    stats = _sales_stats(conn, product["id"], 28)
    qty = conn.execute(
        "SELECT qty FROM stock WHERE product_id = ?", (product["id"],)
    ).fetchone()["qty"]
    expected = round(stats["avg_normal"] * days, 1)
    result = {
        "item": product["name"],
        "unit": product["unit"],
        "days": days,
        "avg_daily_sales_used": stats["avg_normal"],
        "expected_units": expected,
        "current_stock": qty,
        "shortfall": max(0, round(expected - qty)),
        "shelf_life_days": product["shelf_life_days"],
    }
    if stats["promo_days"]:
        result["note"] = (
            f"{stats['promo_days']} promo days in the last 28 days were excluded "
            f"(sales were {stats['avg_promo']}/day during the promo vs "
            f"{stats['avg_normal']}/day normally)."
        )
    return result


@safe_tool
def get_suppliers(item: str) -> dict:
    """Suppliers for one item: name, price per unit, lead_time_days, in_stock
    and min_order. The first supplier listed is the usual one. Always check
    in_stock and lead time before ordering; never order from a supplier with
    in_stock=false.
    """
    conn = _connect()
    product, error = _find_product(conn, item)
    if error:
        return error
    suppliers = _load_suppliers().get(product["name"], [])
    result = {"item": product["name"], "unit": product["unit"], "suppliers": suppliers}
    if suppliers and not suppliers[0]["in_stock"]:
        available = [s["name"] for s in suppliers if s["in_stock"]]
        result["note"] = (
            f"Usual supplier {suppliers[0]['name']} is OUT OF STOCK. "
            + (f"Available: {', '.join(available)}." if available else "No supplier has stock.")
        )
    return result


class POLine(TypedDict):
    """One line of a purchase order."""
    item: str
    qty: int


@safe_tool
def build_po_draft(supplier: str, lines: list[POLine], reason: str) -> dict:
    """Check a purchase order and work out its totals. Writes nothing.
    Returns the draft as a dict, or {"error": ...}."""
    conn = _connect()
    catalog = _load_suppliers()
    if not isinstance(lines, list) or not lines:
        return {"error": "lines must be a non-empty list of {item, qty}."}

    out_lines, problems, lead_times = [], [], []
    for line in lines:
        if not isinstance(line, dict) or "item" not in line or "qty" not in line:
            problems.append(f"Bad line {line!r}: each line needs item and qty.")
            continue
        product, error = _find_product(conn, line["item"])
        if error:
            problems.append(error["error"])
            continue
        try:
            qty = int(line["qty"])
        except (TypeError, ValueError):
            problems.append(f"{product['name']}: qty must be a whole number.")
            continue
        offers = catalog.get(product["name"], [])
        offer = next((s for s in offers if s["name"].lower() == str(supplier).strip().lower()), None)
        if offer is None:
            names = ", ".join(s["name"] for s in offers) or "none"
            problems.append(f"{supplier} does not supply {product['name']}. Suppliers: {names}.")
        elif not offer["in_stock"]:
            problems.append(f"{offer['name']} is out of stock for {product['name']}.")
        elif qty < offer["min_order"]:
            problems.append(f"{product['name']}: qty {qty} is below {offer['name']}'s min_order {offer['min_order']}.")
        else:
            lead_times.append(offer["lead_time_days"])
            out_lines.append({
                "item": product["name"],
                "qty": qty,
                "unit": product["unit"],
                "unit_price": offer["price"],
                "line_total": round(qty * offer["price"], 2),
            })
            supplier_name = offer["name"]
    if problems:
        return {"error": "Draft not created. " + " ".join(problems)}

    return {
        "type": "po",
        "status": "draft",
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "supplier": supplier_name,
        "lines": out_lines,
        "total_cost": round(sum(line["line_total"] for line in out_lines), 2),
        # An ESTIMATE: today plus the supplier's usual lead time. It ignores
        # weekends, cut-off times and the day the order is really sent, and
        # the supplier has confirmed nothing.
        "lead_time_days": max(lead_times),
        "expected_delivery_date": (date.today() + timedelta(days=max(lead_times))).isoformat(),
        "reason": str(reason),
    }


def create_po_draft(supplier: str, lines: list[POLine], reason: str) -> dict:
    """Propose a purchase order for ONE supplier. It is saved to
    drafts/po_<timestamp>.json for the manager.

    Nothing is sent to the supplier: the manager reviews it first, and may
    approve or reject it. `lines` is a list like [{"item": "Milk", "qty": 96}].
    `reason` is one or two sentences on why (stock, sales rate, lead time).
    Make one per supplier. Fails with an error if the supplier does not sell
    an item, is out of stock, or qty is below the supplier's min_order.
    The result's expected_delivery_date is only an estimate (today plus the
    supplier's usual lead_time_days), not a confirmed date.
    The result's status is draft_created, approved or rejected.
    """
    draft = build_po_draft(supplier, lines, reason)
    return draft if "error" in draft else save_draft(draft)


@safe_tool
def build_promo_draft(batch_id: int, discount_pct: int, days: int, reason: str) -> dict:
    """Check a discount promo and work out its price and dates. Writes nothing.
    Returns the draft as a dict, or {"error": ...}."""
    conn = _connect()
    try:
        batch_id, discount_pct, days = int(batch_id), int(discount_pct), int(days)
    except (TypeError, ValueError):
        return {"error": "batch_id, discount_pct and days must be whole numbers."}

    batch = next((b for b in _batch_outlook(conn) if b["batch_id"] == batch_id), None)
    if batch is None:
        return {"error": f"Batch #{batch_id} not found (or already expired). "
                         "Use get_expiring_batches to see batch ids."}
    if not 5 <= discount_pct <= 70:
        return {"error": "discount_pct must be between 5 and 70."}
    max_days = batch["selling_days_left"]  # today through the expiry date
    if not 1 <= days <= max_days:
        return {"error": f"days must be between 1 and {max_days} (the batch can be sold "
                         f"through {batch['expiry_date']})."}
    if not batch["waste_risk"]:
        return {"error": f"Draft not created. Batch #{batch_id} ({batch['item']}) is expected to "
                         f"sell out before expiry at the normal rate of {batch['avg_daily_sales']}/day. "
                         "A discount would only lose margin."}
    running = _active_promo(conn, batch["product_id"])
    if running:
        return {"error": f"Draft not created. {batch['item']} already has a {running['discount_pct']}% "
                         f"promo running until {running['end_date']}."}

    price = conn.execute(
        "SELECT unit_price FROM products WHERE id = ?", (batch["product_id"],)
    ).fetchone()["unit_price"]
    return {
        "type": "promo",
        "status": "draft",
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "batch_id": batch_id,
        "product_id": batch["product_id"],
        "item": batch["item"],
        "batch_qty": batch["qty"],
        "expiry_date": batch["expiry_date"],
        "discount_pct": discount_pct,
        "normal_price": price,
        "promo_price": round(price * (1 - discount_pct / 100), 2),
        "start_date": date.today().isoformat(),
        "end_date": (date.today() + timedelta(days=days - 1)).isoformat(),
        "expected_unsold_without_promo": batch["expected_unsold"],
        "reason": str(reason),
    }


def create_promo_draft(batch_id: int, discount_pct: int, days: int, reason: str) -> dict:
    """Propose a discount promo for one expiring batch. It is saved to
    drafts/promo_<timestamp>.json for the manager.

    Nothing changes in the shop unless the manager approves it. Only use this
    for batches where get_expiring_batches shows waste_risk=true. Fails with
    an error for a batch that is expected to sell out on its own, or whose
    item already has a promo running. discount_pct is 5-70. days is how long
    the promo runs, starting today: at most the batch's selling_days_left,
    which makes it end on the expiry date.
    The result's status is draft_created, approved or rejected.
    """
    draft = build_promo_draft(batch_id, discount_pct, days, reason)
    return draft if "error" in draft else save_draft(draft)


@safe_tool
def save_draft(draft: dict, decision: str | None = None, note: str = "") -> dict:
    """Write a draft built by build_po_draft / build_promo_draft to drafts/.

    decision is the manager's answer:
      None       nobody was asked: the file is a plain draft (the default)
      "approve"  the file is marked approved; an approved promo is also added
                 to the promos table, so the discount is really in force
      "reject"   the file is marked rejected and nothing else happens
    Returns the small result dict that goes back to the model.
    """
    draft = dict(draft)
    kind = draft["type"]
    result = {key: draft[key] for key in
              ("supplier", "lines", "total_cost", "lead_time_days", "expected_delivery_date",
               "batch_id", "item", "discount_pct", "promo_price", "end_date") if key in draft}

    if decision is None:
        draft["status"] = "draft"
        result["status"] = "draft_created"
    else:
        draft["status"] = "approved" if decision == "approve" else "rejected"
        draft["decided_at"] = datetime.now().isoformat(timespec="seconds")
        draft["manager_note"] = str(note or "")
        result["status"] = draft["status"]
        if decision == "approve":
            # Approved means "exactly as proposed": the model must not treat
            # it as a request to change anything.
            result["instruction"] = ("The manager APPROVED this exactly as proposed. It is "
                                     "final: do not propose this item again or change it.")
        if decision != "approve":
            result["manager_note"] = draft["manager_note"]
            result["instruction"] = (
                "The manager REJECTED this. Do not propose the same thing again. If the "
                "note asks for a specific change, make ONE revised proposal; otherwise "
                "leave it and tell the manager it was not done.")
        elif kind == "promo":
            draft["promo_id"] = _start_promo(draft)
            result["effect"] = "The promo is now in the promos table: the discount is in force."
        else:
            # There is no supplier system in this demo, so "approved" is as
            # far as a purchase order goes: nothing is sent anywhere.
            result["effect"] = "Marked approved. Sending it to the supplier is still a manual step."

    result["path"] = _write_draft(kind, draft)
    return result


def _active_promo(conn, product_id: int) -> dict | None:
    """The promo running today for this product, if there is one."""
    today = date.today().isoformat()
    row = conn.execute(
        """SELECT id, discount_pct, end_date FROM promos
           WHERE product_id = ? AND start_date <= ? AND end_date >= ? ORDER BY id DESC""",
        (product_id, today, today),
    ).fetchone()
    return {"promo_id": row["id"], "discount_pct": row["discount_pct"],
            "end_date": row["end_date"]} if row else None


def _start_promo(draft: dict) -> int:
    """Add an APPROVED promo to the promos table and return its id.

    This is the only place in the project that writes to the shop database.
    It is reached only from save_draft(decision="approve"), which is only
    called with a decision that came from a human (see agent.py).
    """
    conn = sqlite3.connect(DB_PATH)  # a normal, writable connection
    try:
        new_id = conn.execute("SELECT COALESCE(MAX(id), 0) + 1 FROM promos").fetchone()[0]
        conn.execute(
            "INSERT INTO promos (id, product_id, start_date, end_date, discount_pct) VALUES (?, ?, ?, ?, ?)",
            (new_id, draft["product_id"], draft["start_date"], draft["end_date"], draft["discount_pct"]),
        )
        conn.commit()
        return new_id
    finally:
        conn.close()


@safe_tool
def query_db(sql: str) -> dict:
    """Run ONE read-only SELECT on the shop database, for questions the other
    tools do not cover. Prefer the specific tools when they fit.

    Tables: products(id, name, category, unit, unit_cost, unit_price, shelf_life_days),
    stock(product_id, qty, reorder_level), batches(id, product_id, qty, expiry_date),
    sales(date, product_id, qty, promo_id), promos(id, product_id, start_date,
    end_date, discount_pct). Dates are 'YYYY-MM-DD' text. Returns at most 50 rows.
    The sales table ends YESTERDAY (today has no rows yet), so "the last N
    days" means the N days ending yesterday. sales.qty is units; for revenue
    multiply by products.unit_price, less promos.discount_pct on promo rows.
    INSERT/UPDATE/DELETE and any other statement are rejected.
    """
    statement = str(sql or "").strip().rstrip(";").strip()
    first_word = statement.split(None, 1)[0].lower() if statement else ""
    if first_word not in ("select", "with"):
        return {"error": "Only a single SELECT statement is allowed. The database is read-only."}
    if ";" in statement:
        return {"error": "Only one statement is allowed (no ';')."}
    conn = _connect()  # read-only connection: a write would fail even if it got here
    try:
        cursor = conn.execute(statement)
        rows = cursor.fetchmany(MAX_QUERY_ROWS + 1)
    except sqlite3.Error as exc:
        return {"error": f"SQL error: {exc}"}
    columns = [c[0] for c in cursor.description or []]
    return {
        "columns": columns,
        "rows": [dict(zip(columns, row)) for row in rows[:MAX_QUERY_ROWS]],
        "truncated": len(rows) > MAX_QUERY_ROWS,
    }


# Order matters only for readability; agent.py wraps each as a LangChain tool.
ALL_TOOLS = [
    get_stock, get_sales, get_expiring_batches, forecast_demand,
    get_suppliers, create_po_draft, create_promo_draft, query_db,
]
