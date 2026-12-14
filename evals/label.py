"""Hand-label the judge set: read each packet against its evidence and answer PASS/FAIL per rubric item.

    uv run python evals/label.py --labeler "Your Name"            # label items that have no label yet
    uv run python evals/label.py --labeler "Your Name" --relabel  # go through every item again
    uv run python evals/label.py --show j07                       # print one item, no prompts

Labels go to evals/judge_set/labels.json. Label from the packet and the evidence only: do not look at the judge's
verdict or the perturbation note first (the item header hides both). The rubric is the one in
src/priorauth/judge.py; read it once before you start.
"""
from __future__ import annotations

import argparse
import json
import textwrap
from datetime import datetime
from pathlib import Path

from priorauth.judge import ITEMS

DIR = Path(__file__).resolve().parent / "judge_set"
LABELS = DIR / "labels.json"


def show(item: dict) -> None:
    it = item["input"]
    w = lambda s, ind="    ": print(textwrap.fill(str(s), 110, initial_indent=ind, subsequent_indent=ind))  # noqa: E731
    print(f"\n{'=' * 110}\n{item['item_id']}  {it['order'].get('description')} · {it['insurer']}")
    print(f"STATUS {it['status']} — {it['status_reason']}")
    print(f"missing: {', '.join(it['missing_items']) or '—'} · red flag: {it['red_flag']}")
    for c in it["criteria"]:
        print(f"\n  {c['id']} {c['title']}: {c['status']}  cites {', '.join(c['cited']) or '—'}")
        w(c["rationale"])
        for g in c.get("guardrail_notes") or []:
            w(f"[code] {g}")
    print("\n  SUMMARY")
    w(it["summary"])
    print("\n  EVIDENCE")
    for e in it["evidence"]:
        w(f"[{e['id']}] ({e['kind']}){' CITED' if e['cited'] else ''} {e['content'][:1500 if e['cited'] else 300]}")


def ask(name: str) -> bool:
    while True:
        a = input(f"  {name}? [p]ass / [f]ail: ").strip().lower()
        if a in ("p", "f"):
            return a == "p"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--labeler")
    ap.add_argument("--relabel", action="store_true")
    ap.add_argument("--show")
    args = ap.parse_args()
    items = [json.loads(p.read_text()) for p in sorted((DIR / "items").glob("*.json"))]
    if args.show:
        show(next(i for i in items if i["item_id"] == args.show))
        return 0
    if not args.labeler:
        ap.error("--labeler is required when labelling")
    labels = json.loads(LABELS.read_text()) if LABELS.exists() else {}
    for item in items:
        if item["item_id"] in labels and not args.relabel:
            continue
        show(item)
        lab = {k: ask(k) for k in ITEMS}
        lab["note"] = input("  note (optional): ").strip()
        lab.update(labeler=args.labeler, labeled_at=datetime.now().isoformat(timespec="seconds"))
        labels[item["item_id"]] = lab
        LABELS.write_text(json.dumps(labels, indent=1) + "\n")
    print(f"{len(labels)} labels in {LABELS}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
