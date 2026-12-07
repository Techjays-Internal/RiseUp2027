"""Offline size check of what the tools send back to the model, over the golden set (no LLM).

For every golden question it runs the tool the question needs (the summary, a lookup for each
invoice number, a GSTIN check) and counts the result's tokens. Token counts use tiktoken's
cl100k_base as a stand-in tokenizer: good for before/after comparisons, not for billing.

Run:  .venv/bin/python -m evals.tool_tokens [--data out]
"""

import argparse
import re
from pathlib import Path

import tiktoken

from evals.run_evals import ensure_data, load_cases
from gst_recon.agent.toolkit import Toolkit

INVOICE = re.compile(r"\b[A-Z]{2,4}/\d{4}\b")
GSTIN = re.compile(r"\b\d{2}[A-Z0-9]{13}\b")


def measure(data_dir: Path) -> dict:
    enc = tiktoken.get_encoding("cl100k_base")
    per_case = {}
    for case in load_cases():
        toolkit = Toolkit(data_dir)  # each case is its own run
        calls = [("reconciliation_summary", {})] if "reconciliation_summary" in case["checks"]["must_call"] else []
        calls += [("lookup_invoice", {"invoice_no": n}) for n in INVOICE.findall(case["question"])]
        calls += [("check_gstin", {"gstin": g}) for g in GSTIN.findall(case["question"])]
        per_case[case["id"]] = sum(len(enc.encode(toolkit.call(name, args))) for name, args in calls)
    summary = len(enc.encode(toolkit.call("reconciliation_summary", {})))
    return {"summary_tokens": summary, "avg_per_case": sum(per_case.values()) / len(per_case), "per_case": per_case}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data", default="out", type=Path)
    args = parser.parse_args()
    ensure_data(args.data)
    result = measure(args.data)
    for case_id, tokens in result["per_case"].items():
        print(f"{case_id:30} {tokens:>6}")
    print(f"\nreconciliation_summary: {result['summary_tokens']} tokens; avg per case: {result['avg_per_case']:.0f}")
