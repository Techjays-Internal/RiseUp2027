"""How often does the LLM judge agree with the human labels? (week 3 Phase 2)

    uv run python -m evals.agreement evals/labels/hand_labels.json

Uses only the judge's cached verdicts for the CURRENT rubric (no API calls). After editing the
rubric, re-run `uv run evals --regrade <results.json> --judge` first, then this.

Two numbers per dimension:
- agreement: share of reports where judge and human gave the same verdict.
- Cohen's kappa: agreement corrected for luck. If 90% of reports pass, a judge that always says
  "pass" agrees 90% of the time while measuring nothing; its kappa is 0. Rough reading:
  above 0.8 strong, 0.6-0.8 good, below 0.4 weak.
"""

import json
import sys
from pathlib import Path

from evals.judge import JUDGED, RUBRIC_FILE, _cache_path

TRACE_DIR = Path("traces")


def kappa(pairs: list[tuple[str, str]]) -> float | None:
    n = len(pairs)
    if not n:
        return None
    observed = sum(a == b for a, b in pairs) / n
    cats = {x for p in pairs for x in p}
    expected = sum((sum(a == c for a, _ in pairs) / n) * (sum(b == c for _, b in pairs) / n)
                   for c in cats)
    # Everyone gave the same single verdict (e.g. all pass): kappa is undefined, shown as "-".
    return None if expected == 1 else (observed - expected) / (1 - expected)


def main() -> None:
    labels = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))["labels"]
    labelled = {t: h for t, h in labels.items() if any(d in h for d in JUDGED)}
    if not labelled:
        sys.exit("This file has no verdicts in it - was 'Download labels' clicked before labelling?")
    if len(labelled) < len(labels):
        print(f"Note: {len(labels) - len(labelled)} report(s) have no labels and are skipped.\n")
    labels = labelled
    rubric = RUBRIC_FILE.read_text(encoding="utf-8")
    pairs = {d: [] for d in JUDGED}
    disagreements, missing = [], []
    for trace, human in labels.items():
        cache = _cache_path(str(TRACE_DIR / f"{trace}.jsonl"), rubric)
        if not cache.exists():
            missing.append(human.get("id", trace))
            continue
        judge = json.loads(cache.read_text(encoding="utf-8"))["verdicts"]
        for d in JUDGED:
            if d not in human:
                continue
            pairs[d].append((human[d], judge[d]["verdict"]))
            if human[d] != judge[d]["verdict"]:
                disagreements.append((human.get("id", trace), d, human[d], judge[d]["verdict"],
                                      human.get("note", ""), judge[d]["reasoning"]))

    if missing:
        print(f"No judge verdict for the current rubric: {', '.join(missing)} "
              f"- run the judge first (--regrade ... --judge).\n")
    print(f"{'DIMENSION':<14}{'AGREE':<10}{'%':<7}{'KAPPA':<7}HUMAN FAILS / JUDGE FAILS")
    total_agree = total = 0
    for d in JUDGED:
        p = pairs[d]
        agree = sum(a == b for a, b in p)
        total_agree, total = total_agree + agree, total + len(p)
        k = kappa(p)
        print(f"{d:<14}{f'{agree}/{len(p)}':<10}{f'{100 * agree / max(len(p), 1):.0f}%':<7}"
              f"{'-' if k is None else f'{k:.2f}':<7}"
              f"{sum(a == 'fail' for a, _ in p)} / {sum(b == 'fail' for _, b in p)}")
    print(f"{'overall':<14}{f'{total_agree}/{total}':<10}{100 * total_agree / max(total, 1):.0f}%")

    if disagreements:
        print(f"\n{len(disagreements)} disagreement(s):")
        for cid, d, h, j, note, reason in disagreements:
            print(f"\n- {cid} / {d}: you={h}, judge={j}")
            if note:
                print(f"  your note: {note}")
            print(f"  judge: {reason}")


if __name__ == "__main__":
    main()
