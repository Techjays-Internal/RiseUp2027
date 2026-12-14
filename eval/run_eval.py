"""Score run folders against the hidden answer key with DeepEval metrics.

    python -m eval.run_eval runs/pipeline-1-halvern runs/baseline-halvern ... [--judge sonnet|none]

The answer key lives outside the repo (default ../week3-answer-key/answer_key.json,
or set ANSWER_KEY). Results go to eval/results/scores-rerun.json unless --out is given;
the committed results are eval/results/scores.json.
"""
from __future__ import annotations

import argparse
import json
import sys
import os
import re
from pathlib import Path

os.environ.setdefault("DEEPEVAL_TELEMETRY_OPT_OUT", "YES")

from deepeval.test_case import LLMTestCase  # noqa: E402

from eval.adapters import load_run  # noqa: E402
from eval.metrics import DETERMINISTIC, anchor_judge, scorecard_sample  # noqa: E402

KEY_DEFAULT = Path(__file__).resolve().parents[2] / "week3-answer-key" / "answer_key.json"
SOWS = ("sow-halvern-claims", "sow-cobaltway-tracking", "sow-pellucid-helpdesk")


def sow_of(run_dir: Path) -> str:
    name = run_dir.name
    for s in SOWS:
        short = s.split("-")[1]
        if short in name:
            return s
    raise ValueError(f"cannot tell which SOW {run_dir} is for (name should contain halvern, cobaltway or pellucid)")


def _safe_console():
    for st in (sys.stdout, sys.stderr):
        try:
            st.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def main(argv=None):
    _safe_console()
    ap = argparse.ArgumentParser()
    ap.add_argument("runs", nargs="+", type=Path)
    ap.add_argument("--judge", default="sonnet", help="model alias for the anchor judge, or 'none'")
    ap.add_argument("--out", default="eval/results/scores-rerun.json",
                    help="where to write scores (default keeps the committed eval/results/scores.json untouched)")
    a = ap.parse_args(argv)
    key_all = json.loads(Path(os.environ.get("ANSWER_KEY", KEY_DEFAULT)).read_text(encoding="utf-8"))

    results = []
    for rd in a.runs:
        sow = sow_of(rd)
        run = load_run(rd)
        key = key_all[sow]
        tc = LLMTestCase(input=f"SOW {sow}", actual_output=run["pack_md"][:2000],
                         additional_metadata={"run": run, "key": key})
        row = {"run": rd.name, "sow": sow, "kind": run["kind"], "metrics": {},
               "cost_usd": run["cost_usd"], "seconds": run["seconds"], "check_rounds": run["check_rounds"]}
        for M in DETERMINISTIC:
            m = M()
            m.measure(tc)
            if not m.skipped:
                row["metrics"][m.name] = {"score": m.score, "pass": m.success, "reason": m.reason}
        if a.judge != "none" and run["scorecards_raw"]:
            j = anchor_judge(a.judge)
            jtc = LLMTestCase(input=f"Interview scorecards for the project in SOW {sow}:\n" +
                              re.sub(r"\s+", " ", (Path('inputs') / f'{sow}.md').read_text(encoding='utf-8'))[:3000],
                              actual_output=scorecard_sample(run))
            try:
                j.measure(jtc)
                row["metrics"][j.name] = {"score": round(j.score, 3), "pass": j.score >= j.threshold, "reason": j.reason}
            except Exception as e:  # judge failures are reported, not hidden
                row["metrics"][j.name] = {"score": None, "pass": False, "reason": f"judge error: {e}"}
        results.append(row)
        flag = "PASS" if all(v["pass"] for v in row["metrics"].values()) else "FAIL"
        print(f"{flag} {rd.name}")
        for k, v in row["metrics"].items():
            print(f"   {'ok ' if v['pass'] else 'XX '} {k}: {v['score']}  ({str(v['reason'])[:140]})")

    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(f"\nscores written to {out}")


if __name__ == "__main__":
    main()
