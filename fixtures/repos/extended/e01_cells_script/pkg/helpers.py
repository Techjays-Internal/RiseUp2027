"""Pure helpers: no model calls, no I/O."""


def clean_rows(rows: list[dict]) -> list[dict]:
    """Drop rows with a missing value."""
    return [r for r in rows if r.get("value") is not None]


def summarize(rows: list[dict]) -> str:
    """One-line text summary of the numeric values."""
    values = [r["value"] for r in rows]
    if not values:
        return "no data"
    return f"{len(values)} rows, mean {sum(values) / len(values):.2f}"
