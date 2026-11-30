"""Run Forkcast's evals and compare them with evals/baseline.json.

    uv run python -m evals.run matching                       # offline, deterministic (CI)
    uv run python -m evals.run policy --model gemini-4-live   # live model, needs GEMINI_API_KEY
    uv run python -m evals.run recognition --limit 3
    uv run python -m evals.run all

Reports go to evals/reports/<suite>-<model>.md and .json (or --out DIR). The exit code is 1 when
a suite scores below its baseline (minus the suite's tolerance) for the baseline's model, 2 when
a suite cannot run (for example no API key), else 0. Partial runs (--limit, --only) and other
models are compared and reported but never fail the run. --save-baseline records the scores.
"""

import argparse
import asyncio
import json
import logging
import re
import sys
from datetime import date
from pathlib import Path

from evals.paths import BASELINE, PLATES, REPORTS_DIR, read_json, write_json

log = logging.getLogger("evals")

SUITES = ("matching", "policy", "recognition")
DEFAULT_MODEL = "gemini-4-live"


def model_slug(model: str) -> str:
    return re.sub(r"[^a-z0-9.-]+", "-", model.lower()).strip("-")


def write_report(result: dict, to_markdown, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    # Not Path.with_suffix: "gemini-3.1-flash-live" would lose everything after the dot.
    stem = f"{result['suite']}-{model_slug(result['model'])}"
    (out_dir / f"{stem}.json").write_text(json.dumps(result, indent=2, default=str) + "\n", encoding="utf-8")
    md = out_dir / f"{stem}.md"
    md.write_text(to_markdown(result), encoding="utf-8")
    return md


def compare(result: dict, baseline: dict, partial: bool) -> tuple[bool, list[str]]:
    """(regressed, lines): the run against the suite's baseline."""
    base = baseline.get(result["suite"]) or {}
    metrics = base.get("metrics") or {}
    tol = float(base.get("tolerance", 0.0))
    same_model = base.get("model") == result["model"]
    lines, regressed = [], False
    for name, want in metrics.items():
        got = result["metrics"].get(name)
        if want is None:
            lines.append(f"  {name}: {_fmt(got)} (no baseline yet; record one with --save-baseline)")
            continue
        if got is None:
            lines.append(f"  {name}: no score (baseline {_fmt(want)})")
            regressed = regressed or (same_model and not partial)
            continue
        delta = got - want
        below = got < want - tol - 1e-9
        tag = ""
        if below and same_model and not partial:
            regressed, tag = True, "  REGRESSION"
        elif below:
            tag = "  (below baseline; not gated: " + (
                "partial run)" if partial else f"baseline is {base.get('model')})"
            )
        lines.append(f"  {name}: {_fmt(got)} vs baseline {_fmt(want)} ({delta:+.3f}, tolerance {tol}){tag}")
    return regressed, lines


def save_baseline(result: dict) -> None:
    baseline = read_json(BASELINE) if BASELINE.exists() else {}
    entry = baseline.get(result["suite"], {})
    entry.update(
        {
            "model": result["model"],
            "metrics": {
                k: v for k, v in result["metrics"].items() if k in (entry.get("metrics") or result["metrics"])
            },
            "recorded": date.today().isoformat(),
            "note": "Saved by python -m evals.run --save-baseline.",
        }
    )
    entry.setdefault("tolerance", 0.0 if result["suite"] == "matching" else 0.1)
    baseline[result["suite"]] = entry
    write_json(BASELINE, baseline)


def _fmt(x) -> str:
    return "n/a" if x is None else f"{x:.3f}"


async def run_live(suites: list[str], args, key: str) -> list[tuple[dict, object]]:
    from evals import policy, recognition
    from evals.harness import forkcast_server
    from evals.judge import Judge

    judge = Judge(key, model=args.judge_model)
    out = []
    async with forkcast_server(args.model, warm_cache=not args.cold_cache) as server:
        log.info(
            "Forkcast %s on %s (%s)", args.model, server.base, "warm cache" if not args.cold_cache else "cold"
        )
        if "policy" in suites:
            res = await policy.run(server, judge, limit=args.limit, only=args.only)
            out.append((res, policy.to_markdown))
        if "recognition" in suites:
            res = await recognition.run(
                server, judge, limit=args.limit, only=args.only, plates_path=args.plates
            )
            out.append((res, recognition.to_markdown))
    return out


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        prog="python -m evals.run", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    p.add_argument("suite", choices=[*SUITES, "all"])
    p.add_argument(
        "--model", default=DEFAULT_MODEL, help=f"live model for the server (default {DEFAULT_MODEL})"
    )
    p.add_argument("--judge-model", default="gemini-3.5-flash", help="LLM judge model")
    p.add_argument("--limit", type=int, help="run only the first N cases or plates (smoke test)")
    p.add_argument("--only", nargs="*", help="case or plate ids to run")
    p.add_argument("--out", type=Path, default=REPORTS_DIR, help="report directory (default evals/reports)")
    p.add_argument(
        "--plates", type=Path, default=PLATES, help="plate labels file (default evals/data/plates.json)"
    )
    p.add_argument(
        "--cold-cache", action="store_true", help="do not pre-fill the nutrition cache from fixtures"
    )
    p.add_argument("--save-baseline", action="store_true", help="record these scores as the new baseline")
    p.add_argument("-v", "--verbose", action="store_true", help="show server and harness logs")
    args = p.parse_args(argv)

    logging.basicConfig(
        level=logging.INFO if args.verbose else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    log.setLevel(logging.INFO)
    partial = bool(args.limit or args.only)
    if args.save_baseline and partial:
        print("--save-baseline needs a full run (no --limit or --only)", file=sys.stderr)
        return 2

    suites = list(SUITES) if args.suite == "all" else [args.suite]
    results: list[tuple[dict, object]] = []
    if "matching" in suites:
        from evals import matching

        results.append((matching.run(limit=args.limit), matching.to_markdown))

    live = [s for s in suites if s != "matching"]
    status = 0
    if live:
        from evals.harness import gemini_key

        key = gemini_key()
        if not key:
            print("GEMINI_API_KEY is not set: the live suites need it (put it in .env).", file=sys.stderr)
            status = 2
        else:
            results += asyncio.run(run_live(live, args, key))

    baseline = read_json(BASELINE) if BASELINE.exists() else {}
    for result, to_md in results:
        path = write_report(result, to_md, args.out)
        regressed, lines = compare(result, baseline, partial)
        print(f"{result['suite']} [{result['model']}]: {json.dumps(result['metrics'])}")
        print("\n".join(lines))
        print(f"  report: {path}")
        if args.save_baseline:
            save_baseline(result)
            print(f"  baseline saved to {BASELINE}")
        elif regressed:
            status = max(status, 1)
    return status


if __name__ == "__main__":
    sys.exit(main())
