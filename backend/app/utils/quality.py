"""Data quality for uploads - deterministic, no AI.

- `read_raw`      : the upload with every cell as text (nothing silently coerced).
- `assess_raw`    : finds problems in a raw upload (used to decide if the Data Cleaner must run).
- `validate_clean`: the strict gate every cleaned table must pass before it reaches the UI or TimesFM.

Canonical clean schema (long layout, one row per date + item):
    date (YYYY-MM-DD) | item (text) | quantity (number >= 0) | wasted (number >= 0, optional) | unit (text, optional)
"""

from __future__ import annotations

import io
import re

import numpy as np
import pandas as pd

from app.utils import tabular

REQUIRED = ("date", "item", "quantity")
OPTIONAL = ("wasted", "unit")
MAX_EXAMPLES = 5
NULL_TOKENS = {"", "na", "n/a", "nan", "null", "none", "-", "--", "?", "nil"}


def _examples(values) -> str:
    uniq = list(dict.fromkeys(str(v) for v in values))[:MAX_EXAMPLES]
    return ", ".join(repr(v) for v in uniq)


def read_raw(filename: str, content: bytes) -> pd.DataFrame:
    """Read CSV/XLSX keeping every cell as text. Raises tabular.DataError for unreadable files."""
    name = filename.lower()
    try:
        if name.endswith(".csv"):
            df = pd.read_csv(io.BytesIO(content), dtype=str, keep_default_na=False, encoding_errors="replace")
        elif name.endswith((".xlsx", ".xlsm", ".xls")):
            df = pd.read_excel(io.BytesIO(content), dtype=str, keep_default_na=False)
        else:
            raise tabular.DataError("Upload a .csv or .xlsx file.")
    except tabular.DataError:
        raise
    except Exception as exc:
        raise tabular.DataError(f"Couldn't read the file: {exc}") from exc
    df.columns = [str(c).strip() or f"column_{i + 1}" for i, c in enumerate(df.columns)]
    df = df.apply(lambda col: col.str.strip())
    df = df.loc[~(df == "").all(axis=1)]  # fully blank rows carry nothing
    if df.empty:
        raise tabular.DataError("The file has no rows.")
    if len(df) > tabular.MAX_ROWS:
        raise tabular.DataError(f"The file has {len(df):,} rows; the limit is {tabular.MAX_ROWS:,}.")
    return df.reset_index(drop=True)


def _is_null(s: pd.Series) -> pd.Series:
    return s.isna() | s.astype(str).str.strip().str.lower().isin(NULL_TOKENS)


def _strict_number(s: pd.Series) -> pd.Series:
    return pd.to_numeric(s.where(~_is_null(s)), errors="coerce")


def assess_raw(df: pd.DataFrame) -> list[str]:
    """Problems that would break or distort analysis. Empty list = the file is clean as-is."""
    issues: list[str] = []
    cols = {c: tabular._norm(c) for c in df.columns}

    date_col = next((c for c, n in cols.items() if n in tabular.DATE_NAMES), None)
    if date_col is None:
        best = max(df.columns, key=lambda c: pd.to_datetime(df[c], errors="coerce", format="mixed").notna().mean())
        if pd.to_datetime(df[best], errors="coerce", format="mixed").notna().mean() > 0.6:
            date_col = best
    if date_col is None:
        return ["No date column could be identified."]

    dates = df[date_col]
    null_dates = _is_null(dates)
    if null_dates.any():
        issues.append(f"{int(null_dates.sum())} rows have no date.")
    parsed = pd.to_datetime(dates.where(~null_dates), errors="coerce", format="mixed")
    bad_dates = parsed.isna() & ~null_dates
    if bad_dates.any():
        issues.append(f"{int(bad_dates.sum())} dates can't be read (e.g. {_examples(dates[bad_dates])}).")
    iso = dates.where(~null_dates).dropna().str.fullmatch(r"\d{4}-\d{2}-\d{2}")
    if len(iso) and not iso.all():
        day_first = pd.to_datetime(dates.where(~null_dates), errors="coerce", dayfirst=True, format="mixed")
        if (day_first.dropna() != parsed.reindex(day_first.dropna().index)).any():
            issues.append("Dates use an ambiguous or mixed format (day/month order differs between rows).")
        else:
            issues.append("Dates are not in one consistent format.")

    item_col = next((c for c, n in cols.items() if n in tabular.ITEM_NAMES), None)
    numeric_candidates = [c for c in df.columns if c not in (date_col, item_col) and cols[c] not in tabular.UNIT_NAMES]

    if item_col is not None:
        items = df[item_col]
        blank = _is_null(items)
        if blank.any():
            issues.append(f"{int(blank.sum())} rows have no product name.")
        names = items[~blank].astype(str)
        variants = names.groupby(names.str.lower().str.replace(r"\s+", " ", regex=True)).nunique()
        if (variants > 1).any():
            issues.append(f"Product names differ only by case/spacing for {int((variants > 1).sum())} products.")
        value_cols = [
            c for c in numeric_candidates
            if any(h in cols[c] for h in (*tabular.QTY_HINTS, *tabular.WASTE_HINTS))
        ] or numeric_candidates[:1]  # fmt: skip
        if not value_cols:
            issues.append("No quantity column could be identified.")
        key = [date_col, item_col]
        dupes = df.duplicated(subset=key, keep=False) & ~null_dates & ~blank
        if dupes.any():
            issues.append(f"{int(dupes.sum())} rows repeat the same date and product.")
    else:
        value_cols = numeric_candidates  # wide layout: one column per product
        if not value_cols:
            issues.append("No quantity columns could be identified.")
        dupes = df.duplicated(subset=[date_col], keep=False) & ~null_dates
        if dupes.any():
            issues.append(f"{int(dupes.sum())} rows repeat the same date.")

    for c in value_cols:
        s = df[c]
        nulls = _is_null(s)
        nums = _strict_number(s)
        non_numeric = nums.isna() & ~nulls
        if nulls.any():
            issues.append(f"Column '{c}' has {int(nulls.sum())} missing values.")
        if non_numeric.any():
            issues.append(f"Column '{c}' has {int(non_numeric.sum())} non-numeric values (e.g. {_examples(s[non_numeric])}).")
        if (nums < 0).any():
            issues.append(f"Column '{c}' has {int((nums < 0).sum())} negative values.")
        if np.isinf(nums.fillna(0)).any():
            issues.append(f"Column '{c}' has infinite values.")

    exact = df.duplicated(keep=False)
    if exact.any():
        issues.append(f"{int(exact.sum())} rows are exact duplicates.")
    return issues


def validate_clean(csv_text: str) -> tuple[tabular.LoadedData | None, list[str]]:
    """Strict check of a cleaned table. Returns (normalised data, []) or (None, errors)."""
    try:
        df = pd.read_csv(io.StringIO(csv_text), dtype=str, keep_default_na=False)
    except Exception as exc:
        return None, [f"Output is not a readable table: {exc}"]
    df.columns = [str(c).strip().lower() for c in df.columns]
    errors: list[str] = []

    missing = [c for c in REQUIRED if c not in df.columns]
    if missing:
        return None, [f"Missing required columns: {missing}. Required: {list(REQUIRED)}; optional: {list(OPTIONAL)}."]
    extra = [c for c in df.columns if c not in (*REQUIRED, *OPTIONAL)]
    if extra:
        errors.append(f"Unexpected columns {extra}: keep only {list(REQUIRED)} plus optional {list(OPTIONAL)}.")
    if df.empty:
        return None, ["The cleaned table has no rows."]

    dates = pd.to_datetime(df["date"], format="%Y-%m-%d", errors="coerce")
    if dates.isna().any():
        errors.append(f"{int(dates.isna().sum())} dates are not valid YYYY-MM-DD (e.g. {_examples(df['date'][dates.isna()])}).")

    items = df["item"].str.strip()
    if (items == "").any():
        errors.append(f"{int((items == '').sum())} rows have an empty item.")

    for col in ("quantity", *[c for c in ("wasted",) if c in df.columns]):
        nums = pd.to_numeric(df[col].where(df[col].str.strip() != ""), errors="coerce")
        if nums.isna().any():
            errors.append(f"'{col}' has {int(nums.isna().sum())} missing/non-numeric values (e.g. {_examples(df[col][nums.isna()])}).")
        if (nums < 0).any():
            errors.append(f"'{col}' has {int((nums < 0).sum())} negative values.")
        if np.isinf(nums.fillna(0)).any():
            errors.append(f"'{col}' has infinite values.")

    dup = df.assign(_i=items).duplicated(subset=["date", "_i"], keep=False)
    if dup.any():
        sample = df.loc[dup, ["date", "item"]].head(3).to_dict("records")
        errors.append(f"{int(dup.sum())} rows repeat the same date + item (e.g. {sample}); aggregate or de-duplicate them.")

    if errors:
        return None, errors

    typed = pd.DataFrame(
        {
            "date": dates.dt.strftime("%Y-%m-%d"),
            "item": items,
            "quantity": pd.to_numeric(df["quantity"]),
        }
    )
    if "wasted" in df.columns:
        typed["quantity_wasted"] = pd.to_numeric(df["wasted"])
    if "unit" in df.columns:
        typed["unit"] = df["unit"].replace("", np.nan)
    try:
        loaded = tabular.normalise(typed)
    except tabular.DataError as exc:
        return None, [str(exc)]
    return loaded, []
