"""Tools for the expense agent. Errors are returned as dicts, never raised."""
import csv
import json
import os
from datetime import date, datetime, timedelta
from pathlib import Path

BASE = Path(__file__).parent
DATA = BASE / "data"
OUTPUT = BASE / "output"
TODAY = os.getenv("TODAY", "2026-12-04")  # fixed 'today' so results are repeatable


def _safe(filename: str):
    return os.path.basename(filename) == filename


def _read_csv(path: Path) -> list:
    with open(path, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        r["amount"] = float(r["amount"])
    return rows


def list_files() -> dict:
    return {"transaction_files": sorted(p.name for p in DATA.glob("*.csv") if p.name != "history.csv")}


def read_transactions(filename: str) -> dict:
    if not _safe(filename):
        return {"error": "Invalid filename. Use a name from list_files."}
    path = DATA / filename
    if not path.exists() or filename == "history.csv":
        return {"error": f"File not found: {filename}. Call list_files first."}
    return {"filename": filename, "rows": _read_csv(path)}


def get_history(merchant: str) -> dict:
    """Past spending (Oct-Nov) for a merchant: count, average, min, max."""
    rows = [r for r in _read_csv(DATA / "history.csv") if merchant.lower() in r["merchant"].lower()]
    if not rows:
        return {"merchant": merchant, "count": 0, "note": "No history - new merchant."}
    amts = [r["amount"] for r in rows]
    return {"merchant": merchant, "count": len(amts), "average": round(sum(amts) / len(amts), 2),
            "min": min(amts), "max": max(amts)}


def find_duplicates(filename: str) -> dict:
    """Rows with same date + merchant + amount appearing more than once."""
    data = read_transactions(filename)
    if "error" in data:
        return data
    seen, dups = {}, []
    for r in data["rows"]:
        key = (r["date"], r["merchant"], r["amount"])
        seen[key] = seen.get(key, 0) + 1
    for (d, m, a), n in seen.items():
        if n > 1:
            dups.append({"date": d, "merchant": m, "amount": a, "times": n})
    return {"duplicates": dups}


def list_upcoming_bills(days: int = 7) -> dict:
    today = datetime.strptime(TODAY, "%Y-%m-%d").date()
    end = today + timedelta(days=int(days))
    bills = json.loads((DATA / "bills.json").read_text(encoding="utf-8"))
    due = [b for b in bills if today <= datetime.strptime(b["due"], "%Y-%m-%d").date() <= end]
    return {"today": TODAY, "within_days": int(days), "bills": due}


def save_report(filename: str, rows: list) -> dict:
    """rows: [{date, merchant, amount, category, flag, reason}] -> output/<name>_report.csv"""
    if not _safe(filename):
        return {"error": "Invalid filename."}
    OUTPUT.mkdir(exist_ok=True)
    out = OUTPUT / (Path(filename).stem + "_report.csv")
    cols = ["date", "merchant", "amount", "category", "flag", "reason"]
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({c: r.get(c, "") for c in cols})
    return {"saved_to": out.name, "count": len(rows)}


REGISTRY = {
    "list_files": list_files,
    "read_transactions": read_transactions,
    "get_history": get_history,
    "find_duplicates": find_duplicates,
    "list_upcoming_bills": list_upcoming_bills,
    "save_report": save_report,
}

DECLARATIONS = [
    {"name": "list_files", "description": "List available transaction CSV files.",
     "parameters": {"type": "object", "properties": {}}},
    {"name": "read_transactions", "description": "Read all rows (date, merchant, amount) of one transaction file.",
     "parameters": {"type": "object", "properties": {"filename": {"type": "string"}}, "required": ["filename"]}},
    {"name": "get_history",
     "description": "Get past (Oct-Nov) spending for a merchant: count, average, min, max. count=0 means new merchant.",
     "parameters": {"type": "object", "properties": {"merchant": {"type": "string"}}, "required": ["merchant"]}},
    {"name": "find_duplicates", "description": "Find duplicate charges (same date, merchant, amount) in a transaction file.",
     "parameters": {"type": "object", "properties": {"filename": {"type": "string"}}, "required": ["filename"]}},
    {"name": "list_upcoming_bills", "description": "List bills due within the next N days (default 7).",
     "parameters": {"type": "object", "properties": {"days": {"type": "integer"}}}},
    {"name": "save_report",
     "description": "Save the categorized report: one row per transaction with category and flag.",
     "parameters": {"type": "object", "properties": {
         "filename": {"type": "string", "description": "the transaction file name, e.g. dec_transactions.csv"},
         "rows": {"type": "array", "items": {"type": "object", "properties": {
             "date": {"type": "string"}, "merchant": {"type": "string"}, "amount": {"type": "number"},
             "category": {"type": "string"}, "flag": {"type": "boolean"},
             "reason": {"type": "string", "description": "why flagged, or empty"}},
             "required": ["date", "merchant", "amount", "category", "flag"]}}},
         "required": ["filename", "rows"]}},
]
