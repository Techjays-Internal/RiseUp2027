"""Rescore a saved eval run offline: no API key, no model, no network.

Every eval call writes its full trace (caller turns, model turns, tool calls, guards and the
final outcome) to traces/. This re-runs today's code checks on those saved traces and
rebuilds the report, so anyone can verify the published numbers:

    python -m evals.rescore evals/reports/<run>            rebuild and compare
    python -m evals.rescore evals/reports/<run> --verify   exit 1 if any verdict differs
    make eval-rescore                                      every committed week 3 run

When the checks change (a new always-on check, a fixed grader), rescoring an older run
shows exactly which verdicts the change moved.
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
import time
from pathlib import Path

from voicedesk.config import ROOT
from voicedesk.domain import load_domain

from .run import _pct, load_cases, score, week3_reports, write_report


def rescore(report_dir: Path, out_dir: Path | None = None) -> tuple[dict, dict, list[str]]:
    old = json.loads((report_dir / "report.json").read_text())
    cases = load_cases(load_domain(old.get("domain", "electricity")))
    results, missing = [], []
    for r in old["results"]:
        path = ROOT / r["trace"]
        if not path.exists() or r["case"] not in cases:
            missing.append(r["trace"])
            continue
        trace = json.loads(path.read_text())
        error = (r["checks"].get("no_crash") or {}).get("detail")   # a crash is not in the trace
        results.append(score(cases[r["case"]], r["run"], trace["outcome"], trace["events"],
                             trace["summary"], r["trace"], error))
    meta = {k: v for k, v in old.items() if k in ("provider", "model", "domain", "label", "disabled_tools",
                                                  "tool_faults", "repeat", "prices_usd_per_m")}
    meta["rescored_from"] = str(report_dir.relative_to(ROOT))
    out = out_dir or Path(tempfile.mkdtemp(prefix="rescore-"))
    new = write_report(results, cases, meta, out, time.time())
    changed = [f"{a['case']} run {a['run']}: {a['passed']} -> {b['passed']}"
               for a, b in zip([r for r in old["results"] if r["trace"] not in missing], results)
               if a["passed"] != b["passed"]]
    return old, new, changed + [f"missing trace: {m}" for m in missing]


def from_traces(paths: list[Path], label: str, out_dir: Path) -> dict:
    """Build a report straight from saved eval traces (e.g. a run stopped part-way, or runs
    combined from several sessions). Offline; the verdicts come from today's checks."""
    results, metas, seen = [], [], {}
    domain = None
    for p in sorted(paths):
        trace = json.loads(p.read_text())
        meta = trace["meta"]
        if meta.get("channel") != "eval" or "case" not in meta:
            continue
        domain = domain or meta.get("domain", "electricity")
        metas.append(meta)
        cases = load_cases(load_domain(domain))
        if meta["case"] not in cases:
            continue
        seen[meta["case"]] = seen.get(meta["case"], 0) + 1        # nth run of this case, in time order
        results.append(score(cases[meta["case"]], seen[meta["case"]], trace["outcome"], trace["events"],
                             trace["summary"], str(p.resolve().relative_to(ROOT))))
    cases = load_cases(load_domain(domain or "electricity"))
    from voicedesk.config import load_settings
    st = load_settings()
    meta = {"provider": metas[0]["provider"], "model": metas[0]["model"], "domain": domain, "label": label,
            "disabled_tools": [], "tool_faults": {},
            "prices_usd_per_m": [st.price_in_per_m, st.price_out_per_m],
            "built_from_traces": len(results), "repeat": max(seen.values()) if seen else 1}
    return write_report(results, cases, meta, out_dir, time.time())


def main():
    parser = argparse.ArgumentParser(prog="evals.rescore")
    parser.add_argument("reports", nargs="*", type=Path)
    parser.add_argument("--week3", action="store_true", help="every committed week 3 run")
    parser.add_argument("--verify", action="store_true", help="exit 1 if any verdict differs from the saved report")
    parser.add_argument("--out", type=Path, help="write the rebuilt report here (default: a temp folder)")
    parser.add_argument("--from-traces", nargs="+", type=Path, help="build a new report from these trace files")
    parser.add_argument("--label", default="from-traces")
    args = parser.parse_args()
    if args.from_traces:
        out = args.out or ROOT / "evals" / "reports" / (time.strftime("%Y%m%d-%H%M%S") + f"-{args.label}")
        r = from_traces(args.from_traces, args.label, out)
        print(f"{out.relative_to(ROOT)}: {_pct(r['pass_rate'])} over {r['runs']} runs")
        return
    bad = 0
    for d in args.reports + (week3_reports() if args.week3 else []):
        d = d if d.is_absolute() else ROOT / d
        old, new, changed = rescore(d, args.out)
        same = "same verdicts" if not changed else f"{len(changed)} differ"
        print(f"{d.relative_to(ROOT)}: saved {_pct(old['pass_rate'])} -> rescored {_pct(new['pass_rate'])} "
              f"over {new['runs']} runs ({same})")
        for c in changed:
            print(f"    {c}")
        bad += bool(changed)
    sys.exit(1 if args.verify and bad else 0)


if __name__ == "__main__":
    main()
