"""E01 configuration (``evals/data/agent/config.yaml``) and the shared spend ledger."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from telltale_evals.h02_sets import BudgetExceeded, Ledger
from telltale_evals.suite import DATA_DIR, REPO_ROOT

AGENT_DATA = DATA_DIR / "agent"
CONFIG = AGENT_DATA / "config.yaml"


def _path(x: str) -> Path:
    p = Path(x).expanduser()
    return p if p.is_absolute() else REPO_ROOT / p


@dataclass
class E01Config:
    raw: dict[str, Any]

    @classmethod
    def load(cls, path: Path = CONFIG) -> E01Config:
        return cls(yaml.safe_load(path.read_text(encoding="utf-8")))

    @property
    def ledger_path(self) -> Path:
        return _path(self.raw["spend_ledger"])

    @property
    def budget_usd(self) -> float:
        return float(self.raw["budget_usd"])

    @property
    def gen(self) -> dict[str, Any]:
        return dict(self.raw["generation"])

    @property
    def drafts_dir(self) -> Path:
        return _path(self.gen["drafts_dir"])

    @property
    def out_dir(self) -> Path:
        return _path(self.gen["out_dir"])

    @property
    def runs_dir(self) -> Path:
        return _path(self.raw["runs_dir"])

    @property
    def naming_model(self) -> str:
        return str(self.raw["naming_model"])

    @property
    def weak_model(self) -> str:
        return str(self.raw["weak_model"])

    @property
    def judge(self) -> dict[str, Any]:
        return dict(self.raw["judge"])

    @property
    def split(self) -> dict[str, Any]:
        return dict(self.raw["split"])

    def ledger(self, cap: float | None = None) -> Ledger:
        return Ledger(self.ledger_path, self.budget_usd if cap is None else cap)

    def spent(self, purpose_prefix: str | None = None) -> float:
        """Total (or per purpose prefix, e.g. ``generate``) spend recorded in the ledger."""
        import json  # noqa: PLC0415

        if not self.ledger_path.is_file():
            return 0.0
        rows = [json.loads(x) for x in self.ledger_path.read_text().splitlines() if x.strip()]
        return sum(
            float(r.get("cost_usd", 0.0))
            for r in rows
            if purpose_prefix is None or str(r.get("purpose", "")).startswith(purpose_prefix)
        )


__all__ = ["AGENT_DATA", "BudgetExceeded", "E01Config", "Ledger"]
