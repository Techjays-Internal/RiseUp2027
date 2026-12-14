#!/usr/bin/env python3
"""Check closure reports and give every item a reference ID for citing.
Each report should have: a project code, Key figures, What went well, What could be improved.
Reference IDs: <CODE>-CR-S (summary), <CODE>-CR-KF (key figures), <CODE>-CR-W<n> (went well item n),
<CODE>-CR-I<n> (could be improved item n).
Usage: python3 check_reports.py report1.md [report2.md ...]
Runtime: Python 3.8+, standard library only.
"""
import re, sys

SECTIONS = {"Summary": "S", "Key figures": "KF", "What went well": "W", "What could be improved": "I"}


def parse(path):
    text = open(path, encoding="utf-8").read()
    m = re.search(r"\(([A-Z]{3})\)", text) or re.search(r"\b([A-Z]{3})_", path)
    code = m.group(1) if m else None
    found, items, cur = set(), {}, None
    for line in text.splitlines():
        h = re.match(r"#+\s*(.+)", line)
        if h:
            cur = next((k for k in SECTIONS if h.group(1).strip().lower().startswith(k.lower())), None)
            if cur:
                found.add(cur)
            continue
        b = re.match(r"\s*[-*]\s+(.+)", line)
        if cur in ("What went well", "What could be improved") and b:
            pre = SECTIONS[cur]
            n = sum(1 for k in items if k.startswith(pre)) + 1
            items[f"{pre}{n}"] = b.group(1).strip()
        elif cur == "Summary" and line.strip() and "S" not in items:
            items["S"] = line.strip()
        elif cur == "Key figures" and "blank" in line.lower():
            items.setdefault("KF_blanks", []).append(line.strip())
    return code, found, items


def main(paths):
    problems = 0
    for p in paths:
        code, found, items = parse(p)
        print(p)
        if not code:
            print("  MISSING project code (three capital letters)"); problems += 1; code = "???"
        for s in SECTIONS:
            if s not in found:
                print(f"  MISSING section: {s}"); problems += 1
        for b in items.get("KF_blanks", []):
            print(f"  BLANK figure, reported as found: {b}")
        for k, v in items.items():
            if k != "KF_blanks":
                print(f"  {code}-CR-{k}: {v}")
    print(f"RESULT: {'ALL SECTIONS PRESENT' if not problems else str(problems) + ' problems'}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    main(sys.argv[1:])
