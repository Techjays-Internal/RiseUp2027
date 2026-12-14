"""Loading synthetic cases and the policy file."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

from .config import CASES_DIR, POLICY_PATH, SPLITS_PATH

# Chart sections, keyed by the FHIR-like resource type the tools accept.
RESOURCE_SECTIONS = {
    "Condition": "conditions",
    "Procedure": "procedures",
    "MedicationRequest": "medications",
    "Observation": "observations",
    "ImagingStudy": "imaging",
    "Encounter": "encounters",
    "DocumentReference": "notes",
}


def list_case_ids() -> list[str]:
    return sorted(p.name for p in CASES_DIR.iterdir() if (p / "bundle.json").exists())


def load_splits() -> dict[str, list[str]]:
    """{"dev": [...], "heldout": [...]} from evals/splits.json (empty when the file is missing)."""
    if not SPLITS_PATH.exists():
        return {}
    raw = json.loads(SPLITS_PATH.read_text())
    return {k: v for k, v in raw.items() if isinstance(v, list)}


def split_of(case_id: str) -> str | None:
    return next((name for name, ids in load_splits().items() if case_id in ids), None)


def case_dir(case_id: str) -> Path:
    path = (CASES_DIR / case_id).resolve()
    if path.parent != CASES_DIR.resolve() or not (path / "bundle.json").exists():
        raise KeyError(f"unknown case: {case_id}")
    return path


@lru_cache(maxsize=64)
def _load_bundle_cached(case_id: str, mtime: float) -> dict[str, Any]:
    return json.loads((case_dir(case_id) / "bundle.json").read_text())


def load_bundle(case_id: str) -> dict[str, Any]:
    path = case_dir(case_id) / "bundle.json"
    return _load_bundle_cached(case_id, path.stat().st_mtime)


def load_expected(case_id: str) -> dict[str, Any] | None:
    path = case_dir(case_id) / "expected.json"
    return json.loads(path.read_text()) if path.exists() else None


def note_text(case_id: str, note_id: str) -> str | None:
    bundle = load_bundle(case_id)
    for note in bundle.get("notes", []):
        if note["id"] == note_id:
            return (case_dir(case_id) / note["file"]).read_text()
    return None


def all_record_ids(case_id: str) -> set[str]:
    bundle = load_bundle(case_id)
    return {r["id"] for section in RESOURCE_SECTIONS.values() for r in bundle.get(section, [])}


def find_record(case_id: str, record_id: str) -> tuple[str, dict] | None:
    bundle = load_bundle(case_id)
    for rtype, section in RESOURCE_SECTIONS.items():
        for r in bundle.get(section, []):
            if r["id"] == record_id:
                return rtype, r
    return None


@lru_cache(maxsize=1)
def _policy_cached(mtime: float) -> dict[str, Any]:
    return yaml.safe_load(POLICY_PATH.read_text())


def load_policy() -> dict[str, Any]:
    return _policy_cached(POLICY_PATH.stat().st_mtime)


def insurer_criteria(insurer: str) -> list[dict[str, Any]]:
    """Criteria C1-C5 with this insurer's parameters filled in."""
    policy = load_policy()
    params = policy["insurers"][insurer]
    out = []
    for c in policy["criteria"]:
        out.append({**c, "text": c["text"].format(**params)})
    return out
