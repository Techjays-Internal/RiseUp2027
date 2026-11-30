"""Parse seller catalogs and buyer purchase lists from CSV/XLSX - tolerant but strict about output.

Both are read as text (utils.quality.read_raw), columns are recognised by common names,
numbers like "₹1,250", "5 kg", "12 pcs" are parsed, and bad rows are skipped with a
warning (never guessed). A file with no usable rows is rejected with a clear message.
"""

from __future__ import annotations

import re

import pandas as pd

from app.schemas.procurement import PurchaseLine
from app.utils import quality, tabular

PRODUCT_NAMES = ("product", "product_name", "item", "item_name", "name", "description", "sku", "title")
PRICE_NAMES = ("price", "unit_price", "selling_price", "rate", "mrp", "price_per_unit", "cost")
STOCK_NAMES = ("stock", "in_stock", "available", "available_qty", "inventory", "qty", "quantity")
QTY_NAMES = ("quantity", "qty", "required", "required_qty", "need", "count", "units", "amount")
UNIT_NAMES = ("unit", "uom", "units_of_measure", "pack", "pack_size")
NOTE_NAMES = ("notes", "note", "remarks", "comment", "comments")

MAX_LINES = 500
_NUM = re.compile(r"-?\d+(?:\.\d+)?")


def norm_key(text: str) -> str:
    """Normalised product key: lowercase, alphanumerics only, simple plural -> singular."""
    words = re.sub(r"[^a-z0-9]+", " ", str(text).lower()).split()
    return " ".join(w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w for w in words)


def _col(df: pd.DataFrame, names: tuple[str, ...], exclude: set[str] = frozenset()) -> str | None:
    cols = {c: tabular._norm(c) for c in df.columns if c not in exclude}
    for n in names:
        for c, cn in cols.items():
            if cn == n:
                return c
    for n in names:
        for c, cn in cols.items():
            if n in cn:
                return c
    return None


def _number(value) -> float | None:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    text = str(value).replace(",", "").strip()
    if text.lower() in quality.NULL_TOKENS:
        return None
    m = _NUM.search(text)
    return float(m.group()) if m else None


def _unit_from(value) -> str | None:
    """'5 kg' -> 'kg', '12 pcs' -> 'pcs'."""
    m = re.search(r"\d\s*([a-zA-Z]{1,12})\b", str(value))
    return m.group(1).lower() if m else None


def _text(value) -> str:
    return "" if value is None or (isinstance(value, float) and pd.isna(value)) else " ".join(str(value).split())


def parse_catalog(filename: str, content: bytes) -> tuple[list[dict], list[str]]:
    """Returns ([{product, product_key, unit, price, stock}], warnings)."""
    df = quality.read_raw(filename, content)
    product_col = _col(df, PRODUCT_NAMES)
    price_col = _col(df, PRICE_NAMES, {product_col})
    stock_col = _col(df, STOCK_NAMES, {product_col, price_col})
    unit_col = _col(df, UNIT_NAMES, {product_col, price_col, stock_col})
    missing = [n for n, c in (("product", product_col), ("price", price_col), ("stock", stock_col)) if c is None]
    if missing:
        raise tabular.DataError(
            f"Couldn't find column(s) for {', '.join(missing)}. Expected e.g. product, unit, price, stock."
        )

    rows, warnings, seen = [], [], {}
    for i, r in df.iterrows():
        name = _text(r[product_col])
        price, stock = _number(r[price_col]), _number(r[stock_col])
        line = i + 2  # header is row 1
        if not name:
            warnings.append(f"Row {line}: no product name - skipped.")
            continue
        if price is None or price <= 0:
            warnings.append(f"Row {line} ({name}): price '{r[price_col]}' is not a positive number - skipped.")
            continue
        if stock is None or stock < 0:
            warnings.append(f"Row {line} ({name}): stock '{r[stock_col]}' is not a number >= 0 - skipped.")
            continue
        unit = _text(r[unit_col]) if unit_col else None
        key = norm_key(name)
        if key in seen:
            warnings.append(f"Row {line} ({name}): duplicate product - the later row wins.")
        seen[key] = {"product": name, "product_key": key, "unit": unit or None, "price": round(price, 2), "stock": stock}
    if not seen:
        raise tabular.DataError("No valid products found. " + " ".join(warnings[:3]))
    return list(seen.values()), warnings[:50]


def parse_purchase_list(filename: str, content: bytes) -> tuple[list[PurchaseLine], list[str]]:
    df = quality.read_raw(filename, content)
    item_col = _col(df, PRODUCT_NAMES)
    qty_col = _col(df, QTY_NAMES, {item_col})
    unit_col = _col(df, UNIT_NAMES, {item_col, qty_col})
    note_col = _col(df, NOTE_NAMES, {item_col, qty_col, unit_col})
    if item_col is None or qty_col is None:
        raise tabular.DataError("Couldn't find item and quantity columns. Expected e.g. item, quantity, unit.")

    merged: dict[str, PurchaseLine] = {}
    warnings: list[str] = []
    for i, r in df.iterrows():
        name = _text(r[item_col])
        qty = _number(r[qty_col])
        line = i + 2
        if not name:
            warnings.append(f"Row {line}: no item name - skipped.")
            continue
        if qty is None or qty <= 0:
            warnings.append(f"Row {line} ({name}): quantity '{r[qty_col]}' is not a positive number - skipped.")
            continue
        unit = (_text(r[unit_col]) if unit_col else "") or _unit_from(r[qty_col])
        key = norm_key(name)
        if key in merged:  # same item listed twice: add the quantities
            merged[key].quantity += qty
            warnings.append(f"Row {line} ({name}): listed twice - quantities added.")
            continue
        merged[key] = PurchaseLine(
            item=name, quantity=qty, unit=unit or None, notes=_text(r[note_col]) if note_col else None
        )
    if not merged:
        raise tabular.DataError("No valid items found. " + " ".join(warnings[:3]))
    if len(merged) > MAX_LINES:
        raise tabular.DataError(f"The list has {len(merged)} items; the limit is {MAX_LINES}.")
    return list(merged.values()), warnings[:50]
