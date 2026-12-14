"""Example customer-side mapping layer: raw extractor outputs -> VerdictIQ case-folder JSON.

Written during an integration QA exercise to show how an extractor plugs into VerdictIQ. It is an
example, not part of the verdictiq package: every place a human judgement was needed is tagged
# JUDGEMENT-n and printed when the script runs. See examples/extractors/README.md.

Inputs (fictional samples in examples/extractors/raw/):
  azure_invoice.json   an Azure Document Intelligence prebuilt-invoice result
  llm_invoice.json     a free-form LLM extraction of the same invoice
  erp_ratecard.csv     an ERP rate-card export (the contract)

Usage (from the repo root):
  python examples/extractors/map_to_verdictiq.py <out_case_dir>       --invoice azure examples/extractors/raw/azure_invoice.json       --ratecard examples/extractors/raw/erp_ratecard.csv --csv-date-order DMY
  verdictiq run --case <out_case_dir> --llm mock
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from datetime import date, datetime
from pathlib import Path

# --- normalisation tables (customer-specific config, not derivable from data) -------------
# JUDGEMENT-1: equipment codes. Extractors/ERPs emit 40'HC, 40' HQ, 40HQ, 20', 20' Dry, 20' GP ...
EQUIPMENT = [
    (r"^40\W*(HC|HQ|HIGH\s*CUBE)$", "40HC"),
    (r"^40\W*(GP|DRY|DV|STD)?$", "40GP"),   # bare "40'" assumed dry -- a guess
    (r"^20\W*(GP|DRY|DV|STD)?$", "20GP"),   # bare "20'" assumed dry -- a guess
]
# JUDGEMENT-2: UN/LOCODE -> the city name the contract/invoice uses. VerdictIQ matches lanes
# by squashed string, so INMAA-NLRTM and CHENNAI-ROTTERDAM never match without this table.
LOCODE = {"INMAA": "CHENNAI", "NLRTM": "ROTTERDAM", "INNSA": "NHAVA SHEVA",
          "DEHAM": "HAMBURG", "SGSIN": "SINGAPORE"}

JUDGEMENTS: list[str] = []
WARNINGS: list[str] = []


def note(tag: str, msg: str) -> None:
    JUDGEMENTS.append(f"[{tag}] {msg}")


def equipment(raw: str) -> str:
    s = raw.strip().upper().replace("’", "'")
    for pat, code in EQUIPMENT:
        if re.match(pat, s):
            return code
    raise ValueError(f"unknown equipment code {raw!r}")


def money(raw) -> tuple[float, str | None]:
    """'$2,150.00' / 'USD 5,197.50' / '247.50 (VAT 5%)' -> (amount, currency or None)."""
    if isinstance(raw, (int, float)):
        return float(raw), None
    s = str(raw)
    cur = None
    if re.search(r"\bUSD\b|US\$", s):
        cur = "USD"
    elif "$" in s:
        cur = "USD"   # JUDGEMENT-3: '$' could be USD/SGD/AUD/CAD; we assume USD
        note("J3", f"currency symbol '$' in {s!r} assumed USD")
    m = re.search(r"-?\d[\d,]*(?:\.\d+)?", s)   # first number only: '247.50 (VAT 5%)' -> 247.50
    if not m:
        raise ValueError(f"no amount in {raw!r}")
    return float(m.group().replace(",", "")), cur


def parse_date(raw: str, order: str | None = None) -> date:
    """ISO / '15 Mar 2026' are unambiguous; nn/nn/yyyy needs an explicit order."""
    for fmt in ("%Y-%m-%d", "%d %b %Y", "%d %B %Y", "%b %d, %Y"):
        try:
            return datetime.strptime(raw.strip(), fmt).date()
        except ValueError:
            pass
    m = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", raw.strip())
    if not m:
        raise ValueError(f"unrecognised date {raw!r}")
    a, b, y = map(int, m.groups())
    if order is None:
        raise ValueError(f"ambiguous date {raw!r}: pass --csv-date-order DMY|MDY")
    d, mo = (a, b) if order == "DMY" else (b, a)
    if a <= 12 and b <= 12 and a != b:
        note("J4", f"date {raw!r} is ambiguous (MM/DD vs DD/MM); read as {order}")
    return date(y, mo, d)


# JUDGEMENT-5: lane + equipment + quantity live only inside free text on both invoices.
DESC_RE = re.compile(
    r"(?P<origin>[A-Z][A-Z ]+?)\s+(?:TO|-|->|/)\s+(?P<dest>[A-Z][A-Z ]+?)\s+"
    r"(?:(?P<qty>\d+)\s*[xX]\s*)?(?P<equip>\d{2}\W?\s*[A-Z ]*)$", re.I)


def parse_description(desc: str) -> tuple[str, str, int | None]:
    s = re.sub(r"^\s*OCEAN\s+FREIGHT\s+", "", desc.strip(), flags=re.I)
    m = DESC_RE.match(s)
    if not m:
        raise ValueError(f"cannot parse lane/equipment from description {desc!r}")
    lane = f"{m['origin'].strip().upper()}-{m['dest'].strip().upper()}"
    return lane, equipment(m["equip"]), int(m["qty"]) if m["qty"] else None


# --- extractor-specific mappers ------------------------------------------------------
def from_azure(raw: dict) -> dict:
    doc = raw["analyzeResult"]["documents"][0]
    f = doc["fields"]

    def val(name):
        x = f.get(name)
        if not x:
            return None
        for k in ("valueString", "valueDate", "valueNumber"):
            if k in x:
                return x[k]
        if "valueCurrency" in x:
            return x["valueCurrency"]["amount"]
        return x.get("content")

    conf = {k: v.get("confidence") for k, v in f.items() if isinstance(v, dict) and "confidence" in v}
    note("J6", f"Azure field confidences dropped (no slot in Invoice model): {conf}")
    po = f.get("PurchaseOrder")
    contract_no = po.get("valueString") if po else None
    if contract_no:  # JUDGEMENT-7
        note("J7", f"Azure PurchaseOrder={contract_no!r} (conf {po.get('confidence')}) used as contract_number")
    currency = (f.get("InvoiceTotal", {}).get("valueCurrency") or {}).get("currencyCode") or "USD"

    lines = []
    for i, item in enumerate(f["Items"]["valueArray"], 1):
        o = item["valueObject"]
        lane, svc, qty_in_desc = parse_description(o["Description"]["valueString"])
        qty = o["Quantity"]["valueNumber"]
        if qty_in_desc is not None and qty_in_desc != qty:
            WARNINGS.append(f"line L{i}: quantity column {qty} != quantity in description {qty_in_desc}")
        page = item.get("boundingRegions", [{}])[0].get("pageNumber", 1)
        note("J8", f"line L{i}: bbox polygon dropped; only page {page} kept")
        lines.append({
            "line_id": f"L{i}", "lane": lane, "service": svc, "quantity": qty,
            "rate": o["UnitPrice"]["valueCurrency"]["amount"],
            "amount": o["Amount"]["valueCurrency"]["amount"],
            "description": o["Description"]["valueString"], "page": page,
        })
    inv_no = val("InvoiceId")
    return {
        "doc_id": f"INV-{inv_no}", "invoice_number": inv_no,
        "vendor": val("VendorName"), "buyer": val("CustomerName"),
        "invoice_date": val("InvoiceDate"),  # Azure already normalised 03/15/2026 -> ISO (en-US locale)
        "contract_number": contract_no, "currency": currency, "lines": lines,
        "tax": val("TotalTax") or 0.0, "total": val("InvoiceTotal"),
    }


def from_llm(raw: dict) -> dict:
    lines = []
    for i, it in enumerate(raw["line_items"], 1):
        lane, svc, qty_in_desc = parse_description(it["description"])
        qty = int(float(it["qty"])) if it.get("qty") else qty_in_desc
        if qty_in_desc is not None and qty_in_desc != qty:
            WARNINGS.append(f"line L{i}: qty {qty} != quantity in description {qty_in_desc}")
        lines.append({"line_id": f"L{i}", "lane": lane, "service": svc, "quantity": qty,
                      "rate": money(it["unit_price"])[0], "amount": money(it["total"])[0],
                      "description": it["description"], "page": 1})
    note("J9", "LLM output has no page numbers; page=1 asserted for every line")
    total, cur = money(raw["grand_total"])
    if not raw.get("reference"):
        note("J10", "LLM invoice has no contract reference -> contract_number=None (R6 will fail)")
    return {
        "doc_id": f"INV-{raw['invoice_no']}", "invoice_number": raw["invoice_no"],
        "vendor": raw["supplier"], "buyer": raw["bill_to"],
        "invoice_date": parse_date(raw["date"]).isoformat(),
        "contract_number": raw.get("reference"), "currency": cur or "USD",
        "lines": lines, "tax": money(raw["tax"])[0], "total": total,
        "notes": raw.get("notes", ""),
    }


def from_erp_csv(path: Path, contract_number: str, vendor: str, buyer: str, order: str | None) -> dict:
    rows = list(csv.DictReader(path.open(encoding="utf-8")))
    note("J11", f"ERP CSV has no contract_number/vendor/buyer: supplied by config ({contract_number!r}, {vendor!r}, {buyer!r})")
    note("J12", "ERP CSV has no clause/page: clause synthesised as 'ERP rate card row N', page=1")
    froms = {parse_date(r["valid_from"], order) for r in rows}
    tos = {parse_date(r["valid_to"], order) for r in rows}
    if len(froms) > 1 or len(tos) > 1:  # JUDGEMENT-13: per-row validity collapsed to one term
        note("J13", "per-row validity differs; contract term = widest window (rows outside it lost)")
    rates = []
    for n, r in enumerate(rows, 1):
        def city(x):
            m = re.search(r"\(([A-Z]{5})\)", x)
            return LOCODE.get(m.group(1), x.split("(")[0].strip().upper()) if m else x.strip().upper()
        lane = f"{city(r['origin'])}-{city(r['destination'])}"
        rates.append({"line_id": f"R{n}", "lane": lane, "service": equipment(r["equipment"]),
                      "rate": money(r["rate"])[0], "currency": "USD", "unit": "container",
                      "clause": f"ERP rate card row {n} ({r['lane']})", "page": 1})
    note("J14", "CSV has no currency column: USD assumed")
    return {"doc_id": f"CON-{re.sub(r'[^A-Z0-9]+', '-', contract_number.upper())}",
            "contract_number": contract_number, "vendor": vendor, "buyer": buyer,
            "effective_from": min(froms).isoformat(), "effective_to": max(tos).isoformat(),
            "currency": "USD", "rates": rates}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        description="Map raw extractor output (Azure DI or LLM JSON invoice + ERP rate-card CSV) "
                    "into a VerdictIQ case folder (invoice.json + contract.json).")
    ap.add_argument("out", help="case folder to write (created if missing)")
    ap.add_argument("--invoice", nargs=2, metavar=("KIND", "FILE"), required=True,
                    help="KIND is 'azure' or 'llm'; FILE is the raw extractor JSON")
    ap.add_argument("--ratecard", required=True, help="ERP rate-card CSV (becomes contract.json)")
    ap.add_argument("--csv-date-order", choices=["DMY", "MDY"],
                    help="how to read nn/nn/yyyy dates in the CSV (required if any are ambiguous)")
    ap.add_argument("--contract-number", default="NWF-RC-2026/01",
                    help="contract number for the rate card (the CSV has none)")
    ap.add_argument("--vendor", default="Northwind Freight Ltd", help="vendor on the rate card")
    ap.add_argument("--buyer", default="Contoso Retail", help="buyer on the rate card")
    a = ap.parse_args(argv)

    kind, fpath = a.invoice
    if kind not in ("azure", "llm"):
        ap.error("--invoice KIND must be 'azure' or 'llm'")
    raw = json.loads(Path(fpath).read_text(encoding="utf-8"))
    inv = from_azure(raw) if kind == "azure" else from_llm(raw)
    con = from_erp_csv(Path(a.ratecard), a.contract_number, a.vendor, a.buyer, a.csv_date_order)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "invoice.json").write_text(json.dumps(inv, indent=2), encoding="utf-8")
    (out / "contract.json").write_text(json.dumps(con, indent=2), encoding="utf-8")
    print(f"wrote {out}")
    for j in dict.fromkeys(JUDGEMENTS):
        print("  JUDGEMENT", j)
    for w in WARNINGS:
        print("  WARNING  ", w)
    return 0


if __name__ == "__main__":
    sys.exit(main())
