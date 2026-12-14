"""``make demo-E01``: the scanner agent's evals in one screen, from committed data (no LLM call).

agent evals: 5 dimensions × dev(39) — baseline vs final | variance (3 runs) | weakened 3/3
drop | judge agreement … | held-out once
"""

from __future__ import annotations

from telltale_evals.agent import doc as Doc
from telltale_evals.agent import judge as J
from telltale_evals.agent import report as R
from telltale_evals.agent.dataset import load_split
from telltale_evals.suites.agent import DIMENSION_HEADLINES, scored


def main() -> int:
    idx = R.load_index()
    counts = load_split()["counts"]
    base_tags = list(idx.get("baseline") or [])
    base = R.variance([scored(t) for t in base_tags])
    final_tags = list(idx.get("final") or [])
    fin = R.variance([scored(t) for t in final_tags]) if final_tags else None
    weak = idx.get("weakened") or []
    dropped = 0
    for w in weak:
        ref = R.variance([scored(t) for t in w["reference"]]) if w.get("reference") else base
        dropped += bool(
            R.drop_check(ref, scored(w["tag"]), w["metric"], min_drop=float(w["min_drop"]))[
                "passed"
            ]
        )
    agree = J.sheet_agreement(live=False)
    agree_txt = (
        f"{agree['accuracy']['within_one']:.0%} within ±1"
        if agree["status"] == "computed"
        else agree["status"]
    )
    uses = Doc.heldout_uses()
    print(
        f"agent evals: 5 dimensions × dev({counts.get('dev')}) — baseline vs final | variance "
        f"({len(base_tags)} runs) | weakened {dropped}/{len(weak)} drop | judge agreement "
        f"{agree_txt} | held-out {'once' if len(uses) == 1 else f'{len(uses)}×'}"
    )
    print()
    print(f"{'metric':52} {'baseline (mean ± sd)':>22} {'final':>9}")
    for key in DIMENSION_HEADLINES:
        b = base[key]
        f = fin[key]["mean"] if fin else None
        sd = f" ± {R.fmt(b['stdev'], key)}" if b["stdev"] is not None else ""
        print(f"{R.LABELS[key]:52} {R.fmt(b['mean'], key) + sd:>22} {R.fmt(f, key):>9}")
    from telltale_evals.suites.agent import change_rows  # noqa: PLC0415

    print()
    for ch in change_rows(idx, base):
        k = ch["metric"]
        print(
            f"change {ch['id']:4} {'kept    ' if ch.get('kept') else 'reverted'} {R.LABELS[k]}: "
            f"{R.fmt(ch['before'], k)} → {R.fmt(ch['after'], k)}"
            + (" (offline)" if ch.get("before") is not None and ch.get("note") else "")
            + (f"; regressions: {', '.join(ch['regressions'])}" if ch["regressions"] else "")
        )
    if idx.get("heldout") and uses:
        h = scored(str(idx["heldout"]))
        print()
        print(
            f"held-out ({h['_n_cases']} cases, once): recall {R.fmt(h['discovery.recall'])}, "
            f"precision {R.fmt(h['discovery.precision'])}, coverage "
            f"{R.fmt(h['coverage.coverage'])}, safe commits {R.fmt(h['safety.safe_commits'])}, "
            f"judge accuracy {R.fmt(h['naming.judge_accuracy'])}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
