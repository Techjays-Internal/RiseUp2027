#!/usr/bin/env python3
"""Each project against its own baseline. Exact figures, no rounding beyond 0.1%.
Usage: python3 baselines.py projects.csv
"""
import csv, sys
from datetime import date


def d(v):
    try:
        return date.fromisoformat(v.strip())
    except (ValueError, AttributeError):
        return None


def n(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def fmt(x):
    return "unknown (blank)" if x is None else (str(int(x)) if float(x).is_integer() else str(x))


def main(pfile):
    with open(pfile, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    print("| Project | Go-live slip (days) | Budget variance (k, %) | Change requests | UAT defects | Escaped defects | CSAT (1-5) | Source |")
    print("|---|---|---|---|---|---|---|---|")
    slips, budgets = {}, {}
    for r in rows:
        pid = r["project_id"]
        pg, ag = d(r.get("planned_golive")), d(r.get("actual_golive"))
        slip = (ag - pg).days if pg and ag else None
        pb, ab = n(r.get("planned_budget_k")), n(r.get("actual_budget_k"))
        if pb is not None and ab is not None and pb:
            var_k = ab - pb
            var_pct = round(var_k / pb * 100, 1)
            bud = f"{var_k:+g}, {var_pct:+.1f}%"
            budgets[pid] = var_pct
        else:
            bud = "unknown (blank)"
        if slip is not None:
            slips[pid] = slip
        print(f"| {pid} | {fmt(slip)} | {bud} | {fmt(n(r.get('change_requests_logged')))} | "
              f"{fmt(n(r.get('uat_defects')))} | {fmt(n(r.get('prod_defects_escaped')))} | "
              f"{fmt(n(r.get('client_csat_5pt')))} | projects.csv row {pid} |")
    if slips:
        print(f"\nLargest go-live slip: {max(slips, key=slips.get)} ({max(slips.values())} days)")
    if budgets:
        print(f"Largest budget variance: {max(budgets, key=budgets.get)} ({max(budgets.values()):+.1f}%)")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Usage: python3 baselines.py projects.csv")
    main(sys.argv[1])
