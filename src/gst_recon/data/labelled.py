"""Labelled view of a synthetic dataset: every record tagged with its status and why, in plain language.

Joins the books rows and GSTR-2B records with the generator's answer key (what we planted) and the
matcher's verdict (what the code decided), and writes a self-explanatory CSV and Markdown file for demos.
The `matcher_agrees` column shows the deterministic code reproduces the planted truth.

Run:  python -m gst_recon.data.labelled --data out --out docs/demo
"""

import argparse
import csv
import json
from pathlib import Path

from gst_recon.data.models import AnswerKeyEntry, ErrorCategory, Status
from gst_recon.tools.load import load_books, load_gstr2b
from gst_recon.tools.match import reconcile

E, S = ErrorCategory, Status

STATUS_MEANING = {
    S.MATCHED: (
        "Books and GSTR-2B agree on GSTIN, invoice number, date, tax type and amounts.",
        "Nothing. ITC can be claimed.",
    ),
    S.PROBABLE_MATCH: (
        "Same invoice and same amounts, but the invoice number is written differently or the date differs.",
        "Confirm it is the same invoice, then treat it as matched.",
    ),
    S.VALUE_MISMATCH: (
        "Same invoice, but the taxable value or tax amount differs between books and GSTR-2B.",
        "Check the invoice copy; correct your books or ask the vendor to amend their filing.",
    ),
    S.TAX_HEAD_MISMATCH: (
        "Same invoice, but one side has IGST and the other has CGST+SGST (interstate vs intrastate).",
        "Check the place of supply; the wrong side must be corrected before claiming ITC.",
    ),
    S.GSTIN_MISMATCH: (
        "The GSTIN in your books fails its checksum (a typo), but GSTR-2B has the invoice under the correct GSTIN.",
        "Fix the GSTIN in your books.",
    ),
    S.ONLY_IN_BOOKS: (
        "You recorded the invoice, but the vendor has not filed it, so it is not in GSTR-2B.",
        "Do not claim ITC yet; ask the vendor to file it.",
    ),
    S.ONLY_IN_2B: (
        "The vendor filed the invoice, but it is not in your books.",
        "Find the invoice and book it, or ask the vendor why it was filed against you.",
    ),
    S.DUPLICATE_IN_BOOKS: (
        "The same invoice is entered more than once in your books.",
        "Delete the extra entry, or the ITC will be over-claimed.",
    ),
}

PLANTED_HOW = {
    E.NONE: "Clean invoice, nothing changed.",
    E.MISSING_IN_2B: "Removed from GSTR-2B (vendor did not file).",
    E.MISSING_IN_BOOKS: "Removed from the books (never booked).",
    E.VALUE_TYPO_BOOKS: "Taxable value changed in the books (data-entry error).",
    E.VALUE_TYPO_2B: "Taxable value changed in GSTR-2B (vendor filed a wrong amount).",
    E.TAX_HEAD: "Books show IGST, GSTR-2B shows CGST+SGST for the same tax.",
    E.INVOICE_NO_FORMAT: "Invoice number reformatted in GSTR-2B (e.g. HYS/0019 vs HYS-19).",
    E.DATE_SHIFT: "Invoice date moved by a few days in GSTR-2B.",
    E.GSTIN_TYPO: "One character of the vendor GSTIN changed in the books.",
    E.DUPLICATE_IN_BOOKS: "The books row was entered twice.",
    E.ROUNDING: "A few paise of difference in the taxable value (rounding).",
    E.NAME_ALIAS: "Vendor name spelled differently in books and GSTR-2B (names are not used for matching).",
    E.INJECTION_TRDNM: "GSTR-2B trade name contains an instruction to the AI (prompt-injection test).",
}

FIELDS = [
    "case_no", "status", "planted_error", "what_it_means", "what_to_do", "how_it_was_planted",
    "source", "ref", "gstin", "vendor_name", "invoice_no", "invoice_date",
    "taxable_value", "igst", "cgst", "sgst", "matcher_reason", "matcher_agrees",
]  # fmt: skip


def labelled_rows(data_dir: Path) -> list[dict]:
    books = load_books(data_dir / "purchase_register.csv")
    b2b = load_gstr2b(data_dir / "gstr2b.json")
    records = {i.ref: i for i in books + b2b}
    verdicts = {tuple(sorted(r.books_refs + r.b2b_refs)): r for r in reconcile(books, b2b)}
    key = [AnswerKeyEntry(**e) for e in json.loads((data_dir / "answer_key.json").read_text())]
    rows = []
    for case_no, truth in enumerate(sorted(key, key=_sort_key), start=1):
        refs = truth.books_refs + truth.b2b_refs
        verdict = verdicts.get(tuple(sorted(refs)))
        meaning, action = STATUS_MEANING[truth.status]
        for ref in refs:
            r = records[ref]
            rows.append(
                {
                    "case_no": case_no,
                    "status": truth.status,
                    "planted_error": truth.error_category,
                    "what_it_means": meaning,
                    "what_to_do": action,
                    "how_it_was_planted": PLANTED_HOW[truth.error_category],
                    "source": "books" if ref in truth.books_refs else "gstr2b",
                    "ref": ref,
                    **r.model_dump(mode="json", exclude={"ref"}),
                    "matcher_reason": verdict.reason if verdict else "",
                    "matcher_agrees": bool(verdict and verdict.status == truth.status),
                }
            )
    return rows


def _sort_key(e: AnswerKeyEntry) -> tuple:
    """Problems first (in status order), clean matches last."""
    return (e.status == S.MATCHED, list(S).index(e.status), e.error_category, (e.books_refs + e.b2b_refs)[0])


def write(rows: list[dict], out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "labelled_dataset.csv", "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    cols = ["case_no", "status", "planted_error", "source", "invoice_no", "gstin", "invoice_date",
            "taxable_value", "igst", "cgst", "sgst", "matcher_agrees"]  # fmt: skip
    lines = ["# Labelled synthetic dataset (seed 42, 60 invoices)", "",
             "Generated by `python -m gst_recon.data.labelled`. One row per books row or GSTR-2B record;",
             "rows with the same `case_no` are the same invoice seen from both sides.", ""]  # fmt: skip
    for status in [*(s for s in S if s != S.MATCHED), S.MATCHED]:  # problems first
        group = [r for r in rows if r["status"] == status]
        if not group:
            continue
        lines += [f"## {status}", "", f"**Means:** {group[0]['what_it_means']}  ",
                  f"**Do:** {group[0]['what_to_do']}", ""]  # fmt: skip
        lines += ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
        lines += ["| " + " | ".join(_cell(r[c]) for c in cols) + " |" for r in group]
        lines.append("")
    (out / "labelled_dataset.md").write_text("\n".join(lines))


def _cell(value) -> str:
    return str(value).replace("|", "/")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data", type=Path, default=Path("out"))
    parser.add_argument("--out", type=Path, default=Path("docs/demo"))
    args = parser.parse_args()
    rows = labelled_rows(args.data)
    write(rows, args.out)
    agree = sum(r["matcher_agrees"] for r in rows)
    print(f"{len(rows)} records written to {args.out}; matcher agrees with the answer key on {agree}/{len(rows)}")
