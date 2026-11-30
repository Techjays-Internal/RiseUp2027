"""Turn an uploaded CSV/XLSX into a clean daily table: date, item, quantity[, wasted].

Two layouts are accepted:

- long: one row per (date, item), e.g.  date,item,quantity_sold,quantity_wasted
- wide: one row per date, one numeric column per item, e.g.  date,milk_litres,vadai,tea

Missing days are filled with 0 so every item has a continuous daily series.
"""

from __future__ import annotations

import io
import re

import pandas as pd
from pydantic import BaseModel, ConfigDict

from app.core.exceptions import InvalidInputError

DATE_NAMES = {"date", "day", "sale_date", "sales_date", "order_date", "business_date", "dt"}
ITEM_NAMES = {"item", "item_name", "product", "product_name", "name", "sku", "menu_item", "category"}
QTY_HINTS = ("quantity_sold", "qty_sold", "units_sold", "sold", "quantity", "qty", "units", "sales", "count")
WASTE_HINTS = ("waste", "wasted", "leftover", "unsold", "spoil")
UNIT_NAMES = {"unit", "units_of_measure", "uom"}

MAX_ROWS = 200_000


class DataError(InvalidInputError):
    """Raised when the file can't be understood. The message is shown to the user."""


class LoadedData(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    df: pd.DataFrame  # columns: date (datetime64), item (str), quantity (float), wasted (float, optional)
    layout: str  # "long" or "wide"
    mapping: dict[str, str | list[str] | None]
    units: dict[str, str]


def _norm(col: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(col).strip().lower()).strip("_")


def read_table(filename: str, content: bytes) -> pd.DataFrame:
    name = filename.lower()
    try:
        if name.endswith(".csv"):
            raw = pd.read_csv(io.BytesIO(content))
        elif name.endswith((".xlsx", ".xlsm", ".xls")):
            raw = pd.read_excel(io.BytesIO(content))
        else:
            raise DataError("Upload a .csv or .xlsx file.")
    except DataError:
        raise
    except Exception as exc:
        raise DataError(f"Couldn't read the file: {exc}") from exc
    if raw.empty:
        raise DataError("The file has no rows.")
    if len(raw) > MAX_ROWS:
        raise DataError(f"The file has {len(raw):,} rows; the limit is {MAX_ROWS:,}.")
    return raw


def _find_date_column(df: pd.DataFrame) -> str:
    for col in df.columns:
        if _norm(col) in DATE_NAMES:
            return col
    for col in df.columns:  # first column that mostly parses as dates
        if df[col].dtype == object or "datetime" in str(df[col].dtype):
            parsed = pd.to_datetime(df[col], errors="coerce", format="mixed")
            if parsed.notna().mean() > 0.9:
                return col
    raise DataError("Couldn't find a date column. Name it 'date'.")


def _pick(cols: list[str], hints: tuple[str, ...]) -> str | None:
    normed = {c: _norm(c) for c in cols}
    for hint in hints:
        for col, n in normed.items():
            if n == hint:
                return col
    for hint in hints:
        for col, n in normed.items():
            if hint in n:
                return col
    return None


def normalise(raw: pd.DataFrame) -> LoadedData:
    df = raw.copy()
    date_col = _find_date_column(df)
    df["__date"] = pd.to_datetime(df[date_col], errors="coerce", format="mixed", dayfirst=False)
    df = df.dropna(subset=["__date"])
    if df.empty:
        raise DataError(f"No valid dates in column '{date_col}'.")
    df["__date"] = df["__date"].dt.normalize()

    other = [c for c in raw.columns if c != date_col]
    item_col = next((c for c in other if _norm(c) in ITEM_NAMES), None)
    units: dict[str, str] = {}

    if item_col is not None:
        numeric = [c for c in other if c != item_col and pd.api.types.is_numeric_dtype(df[c])]
        waste_col = _pick(numeric, WASTE_HINTS)
        qty_col = _pick([c for c in numeric if c != waste_col], QTY_HINTS) or next(
            (c for c in numeric if c != waste_col), None
        )
        if qty_col is None:
            raise DataError("Found an item column but no numeric quantity column (e.g. 'quantity_sold').")
        unit_col = next((c for c in other if _norm(c) in UNIT_NAMES), None)
        if unit_col is not None:
            units = (
                df.dropna(subset=[unit_col]).groupby(item_col)[unit_col].first().astype(str).to_dict()
            )
        out = pd.DataFrame(
            {
                "date": df["__date"],
                "item": df[item_col].astype(str).str.strip(),
                "quantity": pd.to_numeric(df[qty_col], errors="coerce"),
            }
        )
        if waste_col is not None:
            out["wasted"] = pd.to_numeric(df[waste_col], errors="coerce")
        layout = "long"
        mapping = {"date": date_col, "item": item_col, "quantity": qty_col, "wasted": waste_col, "unit": unit_col}
    else:
        numeric = [c for c in other if pd.api.types.is_numeric_dtype(df[c])]
        if not numeric:
            raise DataError("No numeric columns found. Add a quantity column per item, or an 'item' + 'quantity' pair.")
        out = df[["__date", *numeric]].melt(id_vars="__date", var_name="item", value_name="quantity")
        out = out.rename(columns={"__date": "date"})
        out["item"] = out["item"].astype(str)
        layout = "wide"
        mapping = {"date": date_col, "items": [str(c) for c in numeric]}

    out = out[out["item"] != ""]
    out["quantity"] = out["quantity"].fillna(0).clip(lower=0)
    agg = {"quantity": "sum"}
    if "wasted" in out:
        out["wasted"] = out["wasted"].fillna(0).clip(lower=0)
        agg["wasted"] = "sum"
    out = out.groupby(["date", "item"], as_index=False).agg(agg)

    # Continuous daily index per item.
    full_dates = pd.date_range(out["date"].min(), out["date"].max(), freq="D")
    items = sorted(out["item"].unique())
    idx = pd.MultiIndex.from_product([full_dates, items], names=["date", "item"])
    out = out.set_index(["date", "item"]).reindex(idx, fill_value=0).reset_index()

    if len(full_dates) < 14:
        raise DataError(f"Only {len(full_dates)} days of data. Upload at least 14 days (60+ works best).")
    return LoadedData(df=out, layout=layout, mapping=mapping, units=units)


def load(filename: str, content: bytes) -> LoadedData:
    return normalise(read_table(filename, content))


def to_records(df: pd.DataFrame) -> list[dict]:
    recs = df.copy()
    recs["date"] = recs["date"].dt.strftime("%Y-%m-%d")
    return recs.to_dict(orient="records")


def from_records(records: list[dict]) -> pd.DataFrame:
    df = pd.DataFrame.from_records(records)
    df["date"] = pd.to_datetime(df["date"])
    return df
