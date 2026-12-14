"""H02 (D-22) suites: the new per-sensor held-out sets (``<sensor>/heldout_h02.yaml``).

Same metrics as ``sensor.heldout`` (M14-T03) on the H02 held-out sets, which were written once
by ``telltale_evals.h02_sets build`` and are never used for tuning or training. Run once per
release, logged: ``uv run python evals/run.py --heldout --suite sensor.heldout_h02``.
"""

from __future__ import annotations

from telltale_evals.suite import EvalContext, SuiteResult, suite
from telltale_evals.suites.sensors import _run_split


@suite(
    "sensor.heldout_h02",
    heldout=True,
    needs="M04, M06, M05",
    description="Per-sensor metrics on the H02 held-out sets (once per release, logged)",
)
def sensor_heldout_h02(ctx: EvalContext) -> SuiteResult:
    return _run_split(ctx, "heldout_h02")
