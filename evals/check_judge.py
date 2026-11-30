"""Measure the claim-against-quote judge on pairs with a known answer.

  python evals/check_judge.py

One model call. Prints each pair with the expected and actual verdict, then the totals.
Refuses to run until a human has checked the expected answers and set
"checked_by_human": true in evals/judge_cases.json.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from storycheck import judge as judge_mod  # noqa: E402
from storycheck.env import ROOT, load_env  # noqa: E402


def main() -> None:
    load_env()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    data = json.loads((ROOT / "evals" / "judge_cases.json").read_text(encoding="utf-8"))
    if not data.get("checked_by_human"):
        sys.exit("evals/judge_cases.json has not been checked by a human yet. "
                 "Check the expected answers, then set \"checked_by_human\": true.")
    pairs = data["pairs"]
    verdicts = judge_mod.judge([{"n": p["n"], "claim": p["claim"], "quotes": p["quotes"]} for p in pairs])
    rows, right = [], 0
    for p in pairs:
        v = verdicts.get(p["n"])
        got = "not judged" if v is None else ("supported" if v["supported"] else "not_supported")
        ok = got == p["expected"]
        right += ok
        rows.append({"n": p["n"], "type": p["type"], "expected": p["expected"], "got": got, "correct": ok,
                     "reason": "" if v is None else v["reason"]})
        print(f"{'RIGHT' if ok else 'WRONG'}  {p['n']:>2}  expected {p['expected']:<14} got {got:<14} {p['type']}")
    bad = [p for p in pairs if p["expected"] == "not_supported"]
    good = [p for p in pairs if p["expected"] == "supported"]
    caught = sum(1 for r in rows if r["expected"] == "not_supported" and r["correct"])
    false_alarm = sum(1 for r in rows if r["expected"] == "supported" and not r["correct"])
    print(f"\n{right}/{len(pairs)} correct. Unsupported claims caught: {caught} of {len(bad)}. "
          f"Supported claims wrongly flagged: {false_alarm} of {len(good)}.")
    out = ROOT / "evals" / "results" / "judge.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps({"date": time.strftime("%Y-%m-%d %H:%M"), "correct": right, "pairs": len(pairs),
                               "unsupported_caught": caught, "unsupported_total": len(bad),
                               "false_alarms": false_alarm, "supported_total": len(good), "rows": rows}, indent=1),
                   encoding="utf-8")
    print(f"results: {out.relative_to(ROOT)}")
    sys.exit(0 if right == len(pairs) else 1)


if __name__ == "__main__":
    main()
