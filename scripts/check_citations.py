#!/usr/bin/env python3
"""Check every record ID and quote in the skill outputs against the source records.
- Every cited record ID must exist in records.csv.
- Every "quote" (ID) must be an exact part of that record's text.
- Every projects.csv row cited must exist.
- A .json file (dashboard data) is checked field by field: every quote object and every evidence ID,
  plus quotes inside the card text.
- Every "quote" (ABC-CR-W1) must be an exact part of that closure report item (use --reports <folder>).
Usage: python3 check_citations.py records.csv projects.csv [--reports <folder>] output1.md [output2.md | patterns.json ...]
"""
import csv, re, sys

QUOTE = re.compile(r'"([^"\n]{3,})"\s*\(([A-Z]{3}-R-\d{3})\)')
RID = re.compile(r'\b([A-Z]{3}-R-\d{3})\b')
CRQ = re.compile(r'"([^"\n]{3,})"\s*\(([A-Z]{3}-CR-(?:S|KF|W\d+|I\d+))\)')
CRID = re.compile(r'\b([A-Z]{3}-CR-(?:S|KF|W\d+|I\d+))\b')
ROW = re.compile(r'projects\.csv,? row `?([A-Z]{3})`?')


def norm(s):
    return s.replace("\u2019", "'").replace("\u2018", "'").replace('""', '"')


def main(rfile, pfile, outputs, reports=None):
    crs = {}
    if reports:
        import os
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '../skill/plays-and-traps/scripts'))
        import check_reports
        for f in sorted(os.listdir(reports)):
            code, _, items = check_reports.parse(os.path.join(reports, f))
            crs.update({f'{code}-CR-{k}': v for k, v in items.items() if k != 'KF_blanks'})
            crs[f'{code}-CR-KF'] = open(os.path.join(reports, f), encoding='utf-8').read()
    recs = {r["record_id"]: r["text"] for r in csv.DictReader(open(rfile, newline="", encoding="utf-8"))}
    pids = {r["project_id"] for r in csv.DictReader(open(pfile, newline="", encoding="utf-8"))}
    total_fail = 0
    for path in outputs:
        text = open(path, encoding="utf-8").read()
        if path.endswith(".json"):
            import json
            data = json.loads(text)
            parts = []
            for p in data["patterns"]:
                parts += [f'"{q["text"]}" ({q["id"]})' for q in p["quotes"]]
                parts += [i for v in p["evidence"].values() for i in v]
                parts += [p.get(k) or "" for k in ("what", "early", "early_story", "diff", "diff_extra", "counter", "check", "pm_note", "pm_text")]
            text = "\n".join(parts)
        ids = set(RID.findall(text))
        bad_ids = sorted(i for i in ids if i not in recs)
        quotes = QUOTE.findall(text)
        bad_q = [(q, i) for q, i in quotes if i not in recs or norm(q.strip(" .…")) not in norm(recs[i])]
        rows = set(ROW.findall(text))
        bad_rows = sorted(r for r in rows if r not in pids)
        crids = set(CRID.findall(text))
        bad_cr = sorted(i for i in crids if i not in crs)
        crq = CRQ.findall(text)
        bad_crq = [(q, i) for q, i in crq if i not in crs or norm(q.strip(" .…")) not in norm(crs[i])]
        fails = len(bad_ids) + len(bad_q) + len(bad_rows) + len(bad_cr) + len(bad_crq)
        total_fail += fails
        print(f"{path}")
        print(f"  record IDs cited: {len(ids)}, unknown: {len(bad_ids)} {bad_ids if bad_ids else ''}")
        print(f"  quotes checked: {len(quotes)}, not word for word: {len(bad_q)}")
        for q, i in bad_q:
            print(f"    FAIL ({i}) \"{q[:80]}\"")
        if crids or reports:
            print(f"  closure report references cited: {len(crids)}, unknown: {len(bad_cr)} {bad_cr if bad_cr else ''}")
            print(f"  report quotes checked: {len(crq)}, not word for word: {len(bad_crq)}")
            for q, i in bad_crq:
                print(f"    FAIL ({i}) \"{q[:80]}\"")
        print(f"  projects.csv rows cited: {sorted(rows)}, unknown: {bad_rows}")
        print(f"  {'PASS' if fails == 0 else 'FAIL'}")
    print(f"\nRESULT: {'ALL PASS' if total_fail == 0 else str(total_fail) + ' problems'}")


if __name__ == "__main__":
    args = sys.argv[1:]
    reports = None
    if "--reports" in args:
        i = args.index("--reports"); reports = args[i + 1]; del args[i:i + 2]
    if len(args) < 3:
        sys.exit(__doc__)
    main(args[0], args[1], args[2:], reports)
