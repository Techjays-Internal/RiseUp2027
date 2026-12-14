"""Suite contract and registry.

A suite is a function ``fn(ctx: EvalContext) -> SuiteResult`` registered with ``@suite``.
It returns metric rows; a row with a ``target`` key is scored against ``evals/targets.yaml``.
Weakened-system checks are rows with ``weakened=True`` whose ``passed`` says whether the
deliberately broken system scored lower (it must, or the eval measures nothing).
"""

from __future__ import annotations

import fnmatch
import json
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

EVALS_DIR = Path(__file__).resolve().parents[2]
REPO_ROOT = EVALS_DIR.parent
DATA_DIR = EVALS_DIR / "data"
RESULTS_DIR = EVALS_DIR / "results"
HELDOUT_LOG = RESULTS_DIR / "heldout_log.jsonl"


@dataclass
class Metric:
    name: str
    value: float | int | str | None
    target: str | None = None  # key in targets.yaml
    unit: str = ""
    ci: tuple[float, float] | None = None
    note: str = ""
    weakened: bool = False
    passed: bool | None = None  # set for weakened checks (and by the scorer for targets)
    detail: dict[str, Any] = field(default_factory=dict)


@dataclass
class SuiteResult:
    metrics: list[Metric] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    artifacts: dict[str, Any] = field(default_factory=dict)

    def add(self, name: str, value: Any, **kw: Any) -> Metric:
        m = Metric(name, value, **kw)
        self.metrics.append(m)
        return m

    def weakened(self, name: str, baseline: float, weakened: float, *, passed: bool, note: str):
        return self.add(
            name,
            weakened,
            weakened=True,
            passed=passed,
            note=note,
            detail={"baseline": baseline, "weakened": weakened},
        )


@dataclass
class EvalContext:
    heldout: bool = False
    fast: bool = False
    live: bool = False  # allow budget-capped live LLM calls (naming judge, D-16 re-record)
    out_dir: Path = RESULTS_DIR
    options: dict[str, Any] = field(default_factory=dict)

    def split(self) -> str:
        return "heldout" if self.heldout else "dev"


SuiteFn = Callable[[EvalContext], SuiteResult]


@dataclass
class Suite:
    name: str
    fn: SuiteFn
    heldout: bool = False  # True = runs only with --heldout (held-out data)
    fast: bool = False  # part of the fast dev subset (CI on push)
    needs: str = ""  # human note: modules / services it needs
    description: str = ""


REGISTRY: dict[str, Suite] = {}


def suite(
    name: str, *, heldout: bool = False, fast: bool = False, needs: str = "", description: str = ""
) -> Callable[[SuiteFn], SuiteFn]:
    def deco(fn: SuiteFn) -> SuiteFn:
        REGISTRY[name] = Suite(name, fn, heldout, fast, needs, description or (fn.__doc__ or ""))
        return fn

    return deco


def select(patterns: list[str] | None) -> list[Suite]:
    if not patterns:
        return list(REGISTRY.values())
    return [s for s in REGISTRY.values() if any(fnmatch.fnmatchcase(s.name, p) for p in patterns)]


class HeldoutRefused(RuntimeError):
    pass


def log_heldout_use(suite_name: str, *, log: Path | None = None, reason: str = "") -> None:
    """Every held-out run is appended to ``evals/results/heldout_log.jsonl``."""
    log = log or HELDOUT_LOG
    log.parent.mkdir(parents=True, exist_ok=True)
    entry = {
        "suite": suite_name,
        "at": datetime.now(UTC).isoformat(timespec="seconds"),
        "unix": time.time(),
        "reason": reason,
    }
    with log.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry) + "\n")
