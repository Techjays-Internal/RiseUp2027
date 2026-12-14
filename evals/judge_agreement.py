"""How often does the judge agree with the hand labels?

    uv run python evals/judge_agreement.py                 # judge every labelled item with the current rubric
    uv run python evals/judge_agreement.py --repeats 2     # twice, to see if the judge agrees with itself

Prints agreement and Cohen's kappa per rubric item and overall, lists every disagreement with the judge's reason,
saves evals/judge_set/agreement_<rubric>_<timestamp>.json and appends one line to evals/judge_set/agreement_log.md.
Acceptance bar (set before measuring): at least 85% agreement on every item and on the overall verdict.
"""
from __future__ import annotations

import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

from priorauth.config import judge_model
from priorauth.judge import ITEMS, RUBRIC_VERSION, judge

DIR = Path(__file__).resolve().parent / "judge_set"
BAR = 85.0


def kappa(pairs: list[tuple[bool, bool]]) -> float | None:
    n = len(pairs)
    if not n:
        return None
    po = sum(a == b for a, b in pairs) / n
    pa, pb = sum(a for a, _ in pairs) / n, sum(b for _, b in pairs) / n
    pe = pa * pb + (1 - pa) * (1 - pb)
    return round((po - pe) / (1 - pe), 2) if pe < 1 else None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repeats", type=int, default=1)
    ap.add_argument("-j", "--concurrency", type=int, default=5)
    args = ap.parse_args()
    labels = json.loads((DIR / "labels.json").read_text())
    items = {p.stem: json.loads(p.read_text()) for p in sorted((DIR / "items").glob("*.json")) if p.stem in labels}
    jobs = [(iid, rep) for rep in range(args.repeats) for iid in items]
    with ThreadPoolExecutor(args.concurrency) as pool:
        verdicts = list(pool.map(lambda job: (job, judge(items[job[0]]["input"])), jobs))

    rows, pairs = [], {k: [] for k in ITEMS + ("overall",)}
    cost = 0.0
    for (iid, rep), v in verdicts:
        cost += v.get("cost_usd") or 0
        lab = labels[iid]
        human = {k: bool(lab[k]) for k in ITEMS}
        human["overall"] = all(human.values())
        got = {k: v["items"][k]["pass"] for k in ITEMS} if v.get("items") else {}
        if got:
            got["overall"] = all(got.values())
        for k in ITEMS + ("overall",):
            if k in got:
                pairs[k].append((human[k], got[k]))
        rows.append({"item_id": iid, "repeat": rep, "case_id": items[iid]["case_id"],
                     "perturbation": (items[iid]["perturbation"] or {}).get("kind"),
                     "human": human, "judge": got, "reasons": {k: v["items"][k]["reason"] for k in got if k != "overall"},
                     "error": v.get("error")})

    stats = {}
    for k, ps in pairs.items():
        agree = sum(a == b for a, b in ps)
        stats[k] = {"agreement_pct": round(100 * agree / len(ps), 1) if ps else None, "kappa": kappa(ps), "n": len(ps),
                    "human_fail": sum(not a for a, _ in ps), "judge_fail": sum(not b for _, b in ps),
                    "judge_missed_fail": sum((not a) and b for a, b in ps),
                    "judge_false_fail": sum(a and (not b) for a, b in ps)}
    ok = all(s["agreement_pct"] is not None and s["agreement_pct"] >= BAR for s in stats.values())

    print(f"rubric {RUBRIC_VERSION} · judge {judge_model()} · {len(items)} labelled items × {args.repeats} · ${cost:.3f}")
    print(f"{'item':<12}{'agree':>8}{'kappa':>8}   human FAIL / judge FAIL / judge missed / judge false-fail")
    for k, s in stats.items():
        print(f"{k:<12}{s['agreement_pct']:>7}%{str(s['kappa']):>8}   {s['human_fail']:>3} / {s['judge_fail']:>3} / "
              f"{s['judge_missed_fail']:>3} / {s['judge_false_fail']:>3}")
    print(f"acceptance bar ({BAR:g}% on every line): {'MET' if ok else 'NOT MET'}")
    for r in rows:
        for k in ITEMS:
            if k in r["judge"] and r["judge"][k] != r["human"][k]:
                print(f"  disagree {r['item_id']} ({r['case_id']}, {r['perturbation'] or 'real'}) {k}: human "
                      f"{'PASS' if r['human'][k] else 'FAIL'}, judge {'PASS' if r['judge'][k] else 'FAIL'} — "
                      f"{r['reasons'][k][:220]}")

    ts = datetime.now().strftime("%Y%m%d-%H%M%S")
    out = {"rubric_version": RUBRIC_VERSION, "judge_model": judge_model(), "at": ts, "items": len(items),
           "repeats": args.repeats, "cost_usd": round(cost, 4), "bar_pct": BAR, "bar_met": ok, "stats": stats,
           "rows": rows, "labelers": sorted({labels[i]["labeler"] for i in items})}
    (DIR / f"agreement_{RUBRIC_VERSION}_{ts}.json").write_text(json.dumps(out, indent=1))
    with (DIR / "agreement_log.md").open("a") as f:
        f.write(f"| {ts} | {RUBRIC_VERSION} | {judge_model()} | {len(items)}×{args.repeats} | "
                + " | ".join(f"{stats[k]['agreement_pct']}% (κ {stats[k]['kappa']})" for k in ITEMS + ("overall",))
                + f" | {'met' if ok else 'not met'} |\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
