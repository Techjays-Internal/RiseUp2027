"""Rule engine: load a rule pack from disk and run its rules over a case bundle."""
from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field

from verdictiq.models import CaseBundle, Contract, Rule, RuleResult
from verdictiq.rules.templates import TEMPLATES

PACKS_DIR: Path = Path(__file__).resolve().parents[3] / "packs"


class Pack(BaseModel):
    pack_id: str
    name: str
    rules: list[Rule]
    precedence: dict[str, Any] = Field(default_factory=dict)
    rules_md: str = ""


def _read_yaml(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def load_pack(pack_dir: Path) -> Pack:
    """Read rules.yaml (required), precedence.yaml and rules.md (optional) from pack_dir."""
    pack_dir = Path(pack_dir)
    rules_path = pack_dir / "rules.yaml"
    if not rules_path.exists():
        raise FileNotFoundError(f"rules.yaml not found in {pack_dir}")
    data = _read_yaml(rules_path)
    md_path = pack_dir / "rules.md"
    return Pack(
        pack_id=data.get("pack_id", pack_dir.name),
        name=data.get("name", pack_dir.name),
        rules=[Rule(**r) for r in data.get("rules", [])],
        precedence=_read_yaml(pack_dir / "precedence.yaml"),
        rules_md=md_path.read_text(encoding="utf-8") if md_path.exists() else "",
    )


def load_pack_by_id(pack_id: str) -> Pack:
    return load_pack(PACKS_DIR / pack_id)


def run_rules(pack: Pack, bundle: CaseBundle, contract: Contract | None) -> list[RuleResult]:
    """Run every enabled rule in the pack. Unknown template -> ValueError."""
    results: list[RuleResult] = []
    for rule in pack.rules:
        if not rule.enabled:
            continue
        template = TEMPLATES.get(rule.template)
        if template is None:
            raise ValueError(f"rule {rule.id}: unknown template {rule.template!r}")
        results.extend(template.evaluate(rule, bundle, contract))
    return results


def failed(results: list[RuleResult]) -> list[RuleResult]:
    return [r for r in results if r.status == "fail"]
