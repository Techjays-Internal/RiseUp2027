"""Generate synthetic daily sales history for several kinds of small business.

Presets: cafe, grocery, pharmacy, bakery. Each writes sample_data/<preset>_sales.csv
(long layout: date, item, unit, quantity_sold, quantity_wasted, weather) at the
project root; the grocery preset also writes a wide-layout .xlsx. All data is
synthetic - no real customer data.

    uv run python scripts/generate_sample_data.py                 # all presets, 120 days
    uv run python scripts/generate_sample_data.py --preset grocery --days 90
"""

from __future__ import annotations

import argparse
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
from pydantic import BaseModel

OUT_DIR = Path(__file__).resolve().parents[2] / "sample_data"


class Item(BaseModel):
    name: str
    unit: str
    base: float  # average weekday sales
    weekend: float = 1.0  # multiplier on Sat/Sun
    rain: float = 1.0  # multiplier on rainy days
    noise: float = 0.12  # std-dev as a fraction of the mean
    perishable: bool = False


class Preset(BaseModel):
    label: str
    weekday_shape: list[float]  # Mon..Sun
    event_boost: float  # multiplier on a few random event days (festival, sale, outbreak...)
    month_start_boost: float = 1.0  # payday effect on the 1st-5th of the month
    items: list[Item]


PRESETS: dict[str, Preset] = {
    "cafe": Preset(
        label="Tea & coffee shop",
        weekday_shape=[0.88, 0.97, 1.0, 1.0, 1.08, 1.0, 1.0],
        event_boost=1.8,
        items=[
            Item(name="Milk", unit="litres", base=22, weekend=1.25, rain=1.15, noise=0.08, perishable=True),
            Item(name="Tea", unit="cups", base=260, weekend=1.2, rain=1.35, noise=0.10),
            Item(name="Filter Coffee", unit="cups", base=140, weekend=1.3, rain=1.2, noise=0.10),
            Item(name="Medu Vadai", unit="pieces", base=110, weekend=1.4, rain=1.3, noise=0.15, perishable=True),
            Item(name="Bajji", unit="pieces", base=60, weekend=1.3, rain=1.6, noise=0.20, perishable=True),
            Item(name="Samosa", unit="pieces", base=70, weekend=1.15, rain=1.25, noise=0.15, perishable=True),
            Item(name="Biscuit Packets", unit="packets", base=35, weekend=0.9, noise=0.20),
        ],
    ),
    "grocery": Preset(
        label="Neighbourhood grocery store",
        weekday_shape=[0.9, 0.92, 0.95, 0.97, 1.05, 1.0, 1.0],
        event_boost=1.5,
        month_start_boost=1.25,
        items=[
            Item(name="Whole Milk", unit="litres", base=48, weekend=1.2, noise=0.08, perishable=True),
            Item(name="Bread Loaf", unit="pieces", base=40, weekend=1.3, noise=0.12, perishable=True),
            Item(name="Eggs", unit="trays", base=14, weekend=1.25, noise=0.15, perishable=True),
            Item(name="Bananas", unit="kg", base=18, weekend=1.15, noise=0.18, perishable=True),
            Item(name="Basmati Rice 5kg", unit="bags", base=9, weekend=1.4, noise=0.25),
            Item(name="Sunflower Oil 1L", unit="bottles", base=16, weekend=1.3, noise=0.2),
            Item(name="Instant Noodles", unit="packs", base=55, weekend=1.1, rain=1.3, noise=0.18),
            Item(name="Detergent 1kg", unit="packs", base=7, weekend=1.35, noise=0.3),
        ],
    ),
    "pharmacy": Preset(
        label="Community pharmacy",
        weekday_shape=[1.1, 1.0, 1.0, 0.98, 1.0, 0.9, 0.7],
        event_boost=1.7,
        items=[
            Item(name="Paracetamol 500mg", unit="strips", base=60, rain=1.35, noise=0.15),
            Item(name="Cough Syrup", unit="bottles", base=14, rain=1.6, noise=0.22),
            Item(name="ORS Sachets", unit="sachets", base=25, rain=1.2, noise=0.25),
            Item(name="Hand Sanitizer", unit="bottles", base=9, noise=0.3),
            Item(name="Vitamin C Tablets", unit="strips", base=12, rain=1.25, noise=0.2),
            Item(name="Bandages", unit="packs", base=8, weekend=1.2, noise=0.3),
            Item(name="Insulin Pens", unit="pens", base=5, noise=0.25),
        ],
    ),
    "bakery": Preset(
        label="Neighbourhood bakery",
        weekday_shape=[0.85, 0.92, 0.95, 1.0, 1.12, 1.0, 1.0],
        event_boost=2.2,
        items=[
            Item(name="Sourdough", unit="loaves", base=35, weekend=1.5, noise=0.12, perishable=True),
            Item(name="Croissant", unit="pieces", base=80, weekend=1.6, noise=0.14, perishable=True),
            Item(name="Cupcakes", unit="pieces", base=45, weekend=1.7, noise=0.2, perishable=True),
            Item(name="Birthday Cake 1kg", unit="cakes", base=6, weekend=1.9, noise=0.35, perishable=True),
            Item(name="Cookies Box", unit="boxes", base=20, weekend=1.3, noise=0.2),
            Item(name="Puff Pastry", unit="pieces", base=120, weekend=1.2, rain=1.25, noise=0.15, perishable=True),
        ],
    ),
}

EVENT_DAYS = 4


def generate(preset: Preset, days: int, seed: int) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    end = date.today() - timedelta(days=1)
    dates = [end - timedelta(days=days - 1 - i) for i in range(days)]
    rainy = rng.random(days) < 0.22
    events = set(rng.choice(days, size=EVENT_DAYS, replace=False).tolist())
    growth = np.linspace(0.95, 1.08, days)  # business slowly getting busier

    rows = []
    for i, d in enumerate(dates):
        wd = d.weekday()
        for it in preset.items:
            mean = it.base * preset.weekday_shape[wd] * growth[i]
            if wd >= 5:
                mean *= it.weekend
            if rainy[i]:
                mean *= it.rain
            if i in events:
                mean *= preset.event_boost
            if d.day <= 5:
                mean *= preset.month_start_boost
            sold = max(0.0, rng.normal(mean, mean * it.noise))
            # Owners prepare / stock perishables by gut feel: what sold plus a cushion.
            prepared = sold * rng.uniform(1.0, 1.35) if it.perishable else sold
            wasted = max(0.0, prepared - sold) if it.perishable else 0.0
            step = 0.5 if it.unit in ("litres", "kg") else 1
            rows.append(
                {
                    "date": d.isoformat(),
                    "item": it.name,
                    "unit": it.unit,
                    "quantity_sold": round(sold / step) * step,
                    "quantity_wasted": round(wasted / step) * step,
                    "weather": "rain" if rainy[i] else "clear",
                }
            )
    return pd.DataFrame(rows)


def make_messy(df: pd.DataFrame, seed: int) -> pd.DataFrame:
    """A realistic messy export of the same data, for testing the Data Cleaner agent."""
    rng = np.random.default_rng(seed)
    out = df.drop(columns=["weather"]).astype(str).copy()
    n = len(out)
    pick = lambda frac: rng.choice(n, size=max(1, int(n * frac)), replace=False)  # noqa: E731
    d = pd.to_datetime(out["date"])
    idx = pick(0.25)
    out.loc[idx, "date"] = d.iloc[idx].dt.strftime("%d/%m/%Y")  # mixed date formats (day-first)
    out.loc[pick(0.02), "quantity_sold"] = ""  # blanks
    out.loc[pick(0.01), "quantity_sold"] = "N/A"
    idx = pick(0.03)
    out.loc[idx, "quantity_sold"] = out.loc[idx, "quantity_sold"].str.replace(".0", "", regex=False) + " pcs"
    idx = pick(0.01)
    out.loc[idx, "quantity_sold"] = "-" + out.loc[idx, "quantity_sold"]  # refunds keyed as negatives
    idx = pick(0.05)
    out.loc[idx, "item"] = out.loc[idx, "item"].str.lower() + " "  # case / spacing variants
    out.loc[pick(0.005), "item"] = ""
    out.loc[pick(0.005), "date"] = "unknown"
    out = pd.concat([out, out.sample(12, random_state=seed)])  # duplicate rows
    out = out.rename(columns={"quantity_sold": "Qty Sold", "quantity_wasted": "Wasted", "item": "Product", "date": "Date"})
    return out.sample(frac=1, random_state=seed).reset_index(drop=True)  # unsorted


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--preset", choices=[*PRESETS, "all"], default="all")
    ap.add_argument("--days", type=int, default=120)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()

    OUT_DIR.mkdir(exist_ok=True)
    names = list(PRESETS) if args.preset == "all" else [args.preset]
    for offset, name in enumerate(names):
        df = generate(PRESETS[name], args.days, args.seed + offset)
        path = OUT_DIR / f"{name}_sales.csv"
        df.to_csv(path, index=False)
        print(f"{PRESETS[name].label:<28} -> {path.name} ({len(df)} rows)")
        if name == "cafe":
            messy_path = OUT_DIR / f"{name}_sales_messy.csv"
            make_messy(df, args.seed).to_csv(messy_path, index=False)
            print(f"{'  messy export (for cleaning)':<28} -> {messy_path.name}")
        if name == "grocery":
            wide = df.pivot_table(index="date", columns="item", values="quantity_sold").reset_index()
            wide_path = OUT_DIR / f"{name}_sales_wide.xlsx"
            wide.to_excel(wide_path, index=False)
            print(f"{'  wide layout':<28} -> {wide_path.name} ({len(wide)} rows)")


if __name__ == "__main__":
    main()
