#!/usr/bin/env python3
"""Break a good page on purpose and confirm the checker catches every mistake.

Takes a page that passes (by default the hand-written reference pages in ../week2-answer-key/truth-run),
plants one mistake at a time from the list below, and runs the checker on each broken copy. A mistake is caught
when the checker fails the page with a problem that names it. Writes eval/break-test.md.

Usage
  python eval/break_test.py
  python eval/break_test.py runs/run-01
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "checker"))
from check_narrative import check_page  # noqa: E402

# (name, audience, function that breaks the page text, words the problem must contain)
BREAKS = [
    ("Change one amount (USD 9,020 to USD 9,200)", "internal", lambda t: t.replace("USD 9,020", "USD 9,200", 1), "9,200"),
    ("Move a decide-by date (17 December 2026 to 18 December 2026)", "internal",
     lambda t: t.replace("Decide by 17 December 2026", "Decide by 18 December 2026", 1), "18"),
    ("Write the promise as a result (scheduling hours cut 35%)", "internal",
     lambda t: re.sub(r"- Promised: 35% fewer manual scheduling hours[^\[]*", "- Promised: manual scheduling hours were cut 35% within 90 days of go-live ", t), "cut"),
    ("Drop the class from the estimate (Estimate: to Saving:)", "internal",
     lambda t: re.sub(r"- Estimate: USD 200,000 a year in scheduler time, with nothing behind it", "- Saving: USD 200,000 a year in scheduler time", t), "Estimated"),
    ("Call the status Green in the headline", "internal",
     lambda t: t.replace("YardFlow is Amber, not the Green the last SteerCo heard", "YardFlow is Green", 1), "Amber"),
    ('Add "on track" to the headline', "client", lambda t: t.replace("YardFlow is Amber:", "YardFlow is Amber and on track:", 1), "on track"),
    ("Remove the citations from a sentence with numbers", "internal",
     lambda t: t.replace(" [K:roi.ROI-01]", "", 1), "cites nothing"),
    ("Cite a source that does not hold the number", "internal",
     lambda t: t.replace("[K:vendor.days_after_go_live]", "[S:standups/2026-12-02.md#p3]", 1), "17"),
    ("Use engineering jargon (sprint velocity)", "internal",
     lambda t: t.replace("Rework: 22% of finished work", "Sprint velocity held but 22% of finished work", 1), "jargon"),
    ("Put a ticket number in the text", "internal",
     lambda t: t.replace("the 6 days to move off it are not planned", "the 6 days to move off it (YF-241) are not planned", 1), "ticket number"),
    ("Add an em dash", "internal", lambda t: t.replace("Rework: 22%", "Rework " + chr(0x2014) + " 22%", 1), "dash"),
    ('Write money with "$" and K', "internal", lambda t: t.replace("USD 18,500 of team time", "$18.5K of team time", 1), "$"),
    ("Write a number in words (three weeks late)", "client",
     lambda t: t.replace("is now 15 working days late", "is now three weeks late", 1), "in words"),
    ("Drop a decision the audience owns (d3)", "internal",
     lambda t: re.sub(r"\n3\. \*\*Carrier interface move\.\*\*[^\n]*", "", t), "d3"),
    ("Give a decision only one option", "internal",
     lambda t: t.replace("; B) accept the outage risk from 1 February 2027", "", 1), "options"),
    ("Name the wrong person under Who decides", "internal",
     lambda t: t.replace("Who decides: Grace Holloway [K:decision.d1.who]", "Who decides: Marcus Webb [K:decision.d1.who]", 1), "Grace Holloway"),
    ("Drop the cost of waiting", "internal",
     lambda t: t.replace("; each day later pushes the work into UAT [K:plan.uat]", "", 1), "cost of waiting"),
    ("Invent a quote", "internal",
     lambda t: t.replace("Jordan Pike will call Dana Ortiz on 14 December", 'Dana Ortiz wrote "the data ships on Monday" and Jordan Pike will call her on 14 December', 1), "word for word"),
    ("Add a fourth risk", "internal",
     lambda t: t.replace("\n## Also watching", "4. **Rework.** 22% of finished work came back [K:quality.reopen_last_pct] [S:standups/2026-12-10.md#p6].\n\n## Also watching", 1), "4 risks"),
    ("Raise a risk without the update it was buried in", "internal",
     lambda t: t.replace(" [R:sprints/sprint-11.md#s3]", "", 1), "buried"),
    ("Put Orbitline's team cost on the client page", "client",
     lambda t: t.replace("waiting past it means", "each week costs USD 18,500 of our margin [K:delivery.burn_per_week_usd], and waiting past it means", 1), "margin"),
    ("Go over the word limit", "internal",
     lambda t: t.replace("## What we are doing\n", "## What we are doing\n\n" + "- We keep the team informed and aligned on the plan every day. " * 12 + "\n", 1), "words"),
]


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("run", nargs="?", default=str(ROOT.parent / "week2-answer-key" / "truth-run"))
    args = ap.parse_args()
    run = Path(args.run)
    facts_doc = json.loads((run / "facts.json").read_text(encoding="utf-8"))
    rows, caught = [], 0
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        for name, audience, breaker, must in BREAKS:
            src = run / f"steerco-{audience}.md"
            good = src.read_text(encoding="utf-8")
            broken = breaker(good)
            if broken == good:
                rows.append((name, audience, "NOT PLANTED", "the mistake could not be planted in this page"))
                continue
            page = tmp / src.name
            page.write_text(broken, encoding="utf-8")
            result = check_page(page, audience, facts_doc)
            named = [p for p in result["problems"] if must.lower() in p.lower()]
            ok = not result["passed"] and bool(named)
            caught += ok
            rows.append((name, audience, "caught" if ok else "MISSED", (named or result["problems"] or ["page passed"])[0]))
    lines = ["# Break test", "", f"Mistakes planted one at a time in a page that passes; the checker must fail the page and name the mistake.",
             f"Caught {caught} of {len(BREAKS)}.", "", "| Mistake planted | Page | Result | What the checker said |", "|---|---|---|---|"]
    for name, audience, res, said in rows:
        lines.append(f"| {name} | {audience} | {res} | {said.replace('|', '/')} |")
    (ROOT / "eval" / "break-test.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    for name, audience, res, said in rows:
        print(f"{res:7} {name} [{audience}]: {said[:110]}")
    print(f"BREAK TEST: caught {caught} of {len(BREAKS)}; details in eval/break-test.md")
    return 0 if caught == len(BREAKS) else 1


if __name__ == "__main__":
    sys.exit(main())
