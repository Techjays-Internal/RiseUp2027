"""Back-test of the no-model baselines over many past days.

For every asking day in the range and every lead time, compare the raw forecast with the
two simple corrections (recent bias, similar-day median) against what actually happened.
This answers "is there anything to correct?" before any model is involved.

  python -m evals.backtest --start 2025-06-01 --end 2026-11-25 --step 3
"""

from __future__ import annotations

import argparse
import datetime as dt
import statistics

from agent.analysis import baseline_corrections
from agent.dataset import SCORED_VARS
from agent.store import FileStore, Store


def baseline_errors(
    store: Store, target: dt.date, lead: int, as_of: dt.date, actual: dict[str, float]
) -> dict[str, dict[str, float]]:
    """Absolute error of each no-model baseline's correction for one forecast.

    Args:
        store: Where the forecast and the history are read from.
        target: The day being forecast.
        lead: Lead time in days of the forecast.
        as_of: The asking day.
        actual: What actually happened on `target`, by variable.

    Returns:
        Method name (as from `baseline_corrections`) to scored variable to
        |corrected - actual|.
    """
    return {
        method: {var: abs(values[var] - actual[var]) for var in SCORED_VARS}
        for method, values in baseline_corrections(store, target, lead, as_of).items()
    }


def main(argv: list[str] | None = None) -> None:
    """Print the mean absolute error of each baseline per lead time over the date range.

    Args:
        argv: Command-line arguments; ``None`` reads them from ``sys.argv``.
    """
    p = argparse.ArgumentParser()
    p.add_argument("--start", default="2025-06-01")
    p.add_argument("--end", default="2026-11-25")
    p.add_argument("--step", type=int, default=3, help="every Nth asking day")
    p.add_argument("--leads", default="1,3,5")
    args = p.parse_args(argv)
    store = FileStore()
    leads = [int(x) for x in args.leads.split(",")]
    errs: dict[tuple, list[float]] = {}
    day = dt.date.fromisoformat(args.start)
    end = dt.date.fromisoformat(args.end)
    while day <= end:
        for lead in leads:
            target = day + dt.timedelta(days=lead)
            actual = store.actual(target)
            if not actual:
                continue
            for method, by_var in baseline_errors(store, target, lead, day, actual).items():
                for var, err in by_var.items():
                    errs.setdefault((lead, method, var), []).append(err)
        day += dt.timedelta(days=args.step)

    print(
        f"Mean absolute error vs actual (asking days {args.start}..{args.end}, "
        f"every {args.step} days)"
    )
    print(f"{'lead':>4} {'method':<12} {'n':>4} {'tmax':>6} {'tmin':>6} {'precip':>7}")
    for lead in leads:
        for method in ("raw", "recent_bias", "analog"):
            row = [errs.get((lead, method, v), []) for v in SCORED_VARS]
            if not row[0]:
                continue
            print(
                f"{lead:>4} {method:<12} {len(row[0]):>4} "
                + " ".join(f"{statistics.fmean(x):>6.2f}" for x in row[:2])
                + f" {statistics.fmean(row[2]):>7.2f}"
            )


if __name__ == "__main__":
    main()
