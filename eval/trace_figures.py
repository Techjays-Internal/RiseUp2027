#!/usr/bin/env python3
"""List the figures and dates on a SteerCo page that a reader cannot trace: written nowhere in the pack and
matching no fact the code computes.

Usage
  python eval/trace_figures.py runs/baseline/steerco-internal.md
  python eval/trace_figures.py runs/run-01/steerco-internal.md --facts runs/run-01/facts.json

A pipeline page passes the checker only when every figure is in the source or computed fact it cites, so this
matters most for a page with no citations, such as the LLM-only baseline. The test is lenient: a figure counts as
traceable if it appears anywhere in the pack or in any computed fact, even an unrelated one. A figure listed here
is not necessarily wrong; the model may have worked it out without showing how. It is a figure nobody can check.
Clause, section, sprint and ticket numbers are skipped.
"""
from __future__ import annotations

import argparse
import re
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from sources import DATA, K_SUFFIX_RE, numbers_in  # noqa: E402

MONTHS = "January|February|March|April|May|June|July|August|September|October|November|December"
DATE_RE = re.compile(rf"\b(\d{{1,2}}) ({MONTHS})(?: (\d{{4}}))?\b")
ISO_RE = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
SKIP_RE = re.compile(r"\[[^\]]+\]|\b(clause|section|sprint|annex)\s+[\d.]+|\b[A-Z]{1,3}-?\d+\b|#\d+", re.I)


def known_dates(text: str) -> set[tuple[int, str]]:
    out = {(int(m.group(1)), m.group(2)) for m in DATE_RE.finditer(text)}
    for m in ISO_RE.finditer(text):
        try:
            d = date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            continue
        out.add((d.day, f"{d:%B}"))
    return out


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("page")
    ap.add_argument("--facts", default=str(ROOT.parent / "week2-answer-key" / "truth-run" / "facts.json"),
                    help="computed facts to accept figures from (default: the reference run's)")
    args = ap.parse_args()
    body = "\n".join(ln for ln in Path(args.page).read_text(encoding="utf-8").splitlines() if not ln.startswith("#"))
    pack = "\n".join(p.read_text(encoding="utf-8", errors="replace") for p in sorted(DATA.rglob("*")) if p.is_file())
    facts = Path(args.facts).read_text(encoding="utf-8") if Path(args.facts).exists() else ""

    dates_ok = known_dates(pack + "\n" + facts)
    bad_dates = sorted({f"{d} {m}" for d, m in ((int(x.group(1)), x.group(2)) for x in DATE_RE.finditer(body))
                        if (d, m) not in dates_ok})
    nums_ok = numbers_in(pack, k_suffix=True) | numbers_in(facts)
    text = SKIP_RE.sub(" ", DATE_RE.sub(" ", body))
    k_vals = {Decimal(m.group(1).replace(",", "")) * 1000 for m in K_SUFFIX_RE.finditer(text)}
    page_nums = numbers_in(K_SUFFIX_RE.sub(" ", text)) | k_vals  # '62k' is the figure 62,000, not 62
    bad_nums = sorted(n for n in page_nums if n not in nums_ok)

    print(f"{args.page}: {len(bad_nums)} figure(s) and {len(bad_dates)} date(s) written nowhere in the pack and "
          f"matching no computed fact")
    for n in bad_nums:
        forms = [format(n, ","), str(n)] + ([f"{n / 1000:g}k", f"{n / 1000:g} k"] if n >= 1000 else [])
        pat = "|".join(rf"(?<![\w.,]){re.escape(f)}(?![\d])" for f in forms)
        where = next((ln.strip() for ln in body.splitlines() if re.search(pat, ln)), "")
        print(f"  figure {format(n, ',')}: {where[:150]}")
    for d in bad_dates:
        where = next((ln.strip() for ln in body.splitlines() if d in ln), "")
        print(f"  date {d}: {where[:150]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
