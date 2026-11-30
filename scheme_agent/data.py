"""Load and validate the public scheme dataset."""

import json
from pathlib import Path

from .state import Profile, Scheme

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
SCHEMES_PATH = DATA_DIR / "schemes.json"


def load_schemes(path: Path | None = None) -> list[Scheme]:
    raw = json.loads((path or SCHEMES_PATH).read_text(encoding="utf-8"))
    schemes = [Scheme.model_validate(item) for item in raw]
    problems = validate_schemes(schemes)
    if problems:
        raise ValueError("invalid scheme data: " + "; ".join(problems))
    return schemes


def validate_schemes(schemes: list[Scheme]) -> list[str]:
    """Return a list of problems; empty means the data is sound."""
    problems: list[str] = []
    fields = set(Profile.model_fields)
    seen: set[str] = set()
    for s in schemes:
        if s.id in seen:
            problems.append(f"{s.id}: duplicate id")
        seen.add(s.id)
        if not s.source_url:
            problems.append(f"{s.id}: missing source_url")
        for r in s.eligibility + [r for g in s.any_of for r in g]:
            if r.field not in fields:
                problems.append(f"{s.id}: rule references unknown profile field '{r.field}'")
    return problems
