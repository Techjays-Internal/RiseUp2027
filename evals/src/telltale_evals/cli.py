"""``python evals/run.py`` (``make evals``): discover suites, run, print and save the scorecard.

    evals/run.py                     all dev suites (held-out suites are skipped)
    evals/run.py --fast              fast dev subset (CI on every push, M14-Q5)
    evals/run.py --suite 'sensor.*'  only matching suites (glob, repeatable)
    evals/run.py --heldout           held-out suites only; each use is logged
    evals/run.py --list              list suites
    evals/run.py --fast --gate       CI: exit by the regression gate (telltale_evals.gate)
Exit codes: 0 all targets and weakened checks pass, 1 a target/check failed or a suite
errored, 2 bad usage (e.g. a held-out suite without --heldout). With ``--gate`` the exit code
is the gate's: 1 only when a metric fell below its target by more than the tolerance (or
below a known gap's ``ci_floor``), a weakened check stopped dropping, or a suite errored.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from telltale_evals.runner import discover_suites, run_suites, write_scorecard
from telltale_evals.suite import REGISTRY, EvalContext, HeldoutRefused, select


def _table(card: dict) -> str:
    rows = [("suite", "metric", "value", "target", "status")]
    for s in card["suites"]:
        if s["status"] in ("error", "skipped"):
            if s["status"] == "error":
                rows.append((s["suite"], "—", "—", "—", f"ERROR {s.get('error', '')[:60]}"))
            continue
        for r in s["metrics"]:
            v = r["value"]
            if isinstance(v, float):
                v = f"{v:.3f}" if abs(v) < 10 else f"{v:,.1f}"
            v = f"{v} {r['unit']}".strip() if v is not None else "—"
            name = ("weakened " if r["weakened"] else "") + r["name"]
            rows.append((s["suite"], name[:44], v, r["target_text"], r["status"]))
    widths = [max(len(str(r[i])) for r in rows) for i in range(5)]
    return "\n".join(
        "  ".join(str(c).ljust(w) for c, w in zip(r, widths, strict=True)) for r in rows
    )


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="evals/run.py", description=__doc__.split("\n")[0])
    ap.add_argument("--suite", action="append", help="glob of suite names (repeatable)")
    ap.add_argument("--heldout", action="store_true", help="run held-out suites (logged)")
    ap.add_argument("--fast", action="store_true", help="fast dev subset only")
    ap.add_argument("--live", action="store_true", help="allow budget-capped live LLM calls")
    ap.add_argument("--list", action="store_true", help="list suites and exit")
    ap.add_argument("--out", type=Path, default=None, help="results dir (default evals/results)")
    ap.add_argument("--no-write", action="store_true", help="print only")
    ap.add_argument(
        "--gate", action="store_true", help="exit by the CI regression gate (target ± tolerance)"
    )
    args = ap.parse_args(argv)

    discover_suites()
    if args.list:
        for s in REGISTRY.values():
            flags = ",".join(f for f, on in (("heldout", s.heldout), ("fast", s.fast)) if on)
            print(f"{s.name:34} {flags:12} {s.description.strip().splitlines()[0][:70]}")
        return 0
    suites = select(args.suite)
    if args.heldout:
        suites = [s for s in suites if s.heldout]
    if not suites:
        print("no suites match", file=sys.stderr)
        return 2
    ctx = EvalContext(heldout=args.heldout, fast=args.fast, live=args.live)
    if args.out:
        ctx.out_dir = args.out
    try:
        card = run_suites(suites, ctx, explicit=bool(args.suite))
    except HeldoutRefused as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 2
    print(_table(card))
    sm = card["summary"]
    print(
        f"weakened checks  dropped  {sm['weakened_pass']}/{sm['weakened_total']}  "
        f"targets {sm['targets_pass']}/{sm['targets_total']} pass"
    )
    if not args.no_write:
        md = write_scorecard(card, ctx.out_dir)
        print(f"scorecard → {md.relative_to(Path.cwd()) if md.is_relative_to(Path.cwd()) else md}")
    if args.gate:
        from telltale_evals.gate import gate_card  # noqa: PLC0415

        rep = gate_card(card)
        print(rep.text())
        return 0 if rep.ok else 1
    bad = sm["errors"] or sm["targets_pass"] < sm["targets_total"]
    bad = bad or sm["weakened_pass"] < sm["weakened_total"]
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
