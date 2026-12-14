"""Compare engine findings with a fixture's ``.expected.yaml`` (DECISIONS.md M00-C9).

Semantics: only keys present on an expected finding are compared; ``findings: []`` means no
finding at all. Each expected finding must match exactly one actual finding; actual findings
left over are mismatches. Expected findings from sensors that are not installed (e.g. M06's
model sensors when only M04 is present) are reported as skipped, not failed, and actual
findings never match against them.
"""

from __future__ import annotations

import difflib
import io
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ruamel.yaml import YAML


@dataclass
class CompareResult:
    expected_path: Path
    matched: list[dict[str, Any]] = field(default_factory=list)
    missing: list[dict[str, Any]] = field(default_factory=list)
    unexpected: list[dict[str, Any]] = field(default_factory=list)
    skipped: list[dict[str, Any]] = field(default_factory=list)
    count_mismatches: dict[str, tuple[Any, Any]] = field(default_factory=dict)
    diff: str = ""

    @property
    def ok(self) -> bool:
        return not self.missing and not self.unexpected and not self.count_mismatches


def expected_path_for(fixture: str | Path) -> Path:
    p = Path(fixture)
    return p.with_name(p.name.removesuffix(".json") + ".expected.yaml")


def load_expected(path: str | Path) -> dict[str, Any]:
    data = YAML(typ="safe").load(Path(path).read_text(encoding="utf-8")) or {}
    if not isinstance(data, dict):
        raise ValueError(f"{path}: expected file must be a mapping")
    return data


def _same(expected: Any, actual: Any) -> bool:
    if isinstance(expected, int | float) and isinstance(actual, int | float):
        return abs(float(expected) - float(actual)) < 1e-9
    return str(expected) == str(actual) if actual is not None else expected is None


def matches(expected: dict[str, Any], actual: dict[str, Any]) -> bool:
    return all(_same(v, actual.get(k)) for k, v in expected.items())


COMPARED_COUNTS = ("sessions", "spans")  # other count keys belong to ingest (M03)


def compare(
    actual: Sequence[dict[str, Any]],
    expected_path: str | Path,
    installed_sensors: Iterable[str] | None = None,
    counts: dict[str, int] | None = None,
) -> CompareResult:
    """Compare actual finding views with the expected file. ``counts`` (sessions, spans) are
    checked against the expected ``counts`` when both sides have the key."""
    path = Path(expected_path)
    doc = load_expected(path)
    expected_all = list(doc.get("findings") or [])
    installed = set(installed_sensors) if installed_sensors is not None else None
    result = CompareResult(path)
    for key in COMPARED_COUNTS:
        exp_count = (doc.get("counts") or {}).get(key)
        if (
            counts is not None
            and exp_count is not None
            and key in counts
            and int(exp_count) != int(counts[key])
        ):
            result.count_mismatches[key] = (exp_count, counts[key])
    expected: list[dict[str, Any]] = []
    for exp in expected_all:
        if installed is not None and exp.get("sensor") not in installed:
            result.skipped.append(exp)
        else:
            expected.append(exp)
    remaining = list(actual)
    for exp in expected:
        hit = next((a for a in remaining if matches(exp, a)), None)
        if hit is None:
            result.missing.append(exp)
        else:
            result.matched.append(exp)
            remaining.remove(hit)
    result.unexpected = remaining
    if result.missing or result.unexpected:
        result.diff = _diff(expected, actual)
    for key, (exp, act) in result.count_mismatches.items():
        result.diff += f"counts.{key}: expected {exp}, actual {act}\n"
    return result


def _project(actual: Sequence[dict[str, Any]], expected: Sequence[dict[str, Any]]) -> list:
    """Actual findings reduced to the keys the expected file uses (for a readable diff)."""
    keys: list[str] = []
    for exp in expected:
        keys.extend(k for k in exp if k not in keys)
    if not keys:
        keys = ["sensor", "label", "severity", "session_id", "endpoint_name", "step"]
    return [{k: a.get(k) for k in keys if k in a} for a in actual]


def _dump(data: Any) -> list[str]:
    yaml = YAML()
    yaml.default_flow_style = False
    buf = io.StringIO()
    yaml.dump({"findings": data}, buf)
    return buf.getvalue().splitlines(keepends=True)


def _diff(expected: Sequence[dict[str, Any]], actual: Sequence[dict[str, Any]]) -> str:
    exp_sorted = sorted(expected, key=lambda d: (str(d.get("sensor")), str(d.get("label"))))
    act_sorted = sorted(
        _project(actual, expected), key=lambda d: (str(d.get("sensor")), str(d.get("label")))
    )
    return "".join(difflib.unified_diff(_dump(exp_sorted), _dump(act_sorted), "expected", "actual"))
