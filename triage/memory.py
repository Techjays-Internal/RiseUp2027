"""Memory: a searchable record of past incidents, built from the other scenarios' answer keys.

The agent sees earlier incidents (alert, root cause, service, fix) as hints for what to check.
The current scenario, and every scenario of the same family (variants of one planted fault),
are always excluded, so memory can never hand the agent this incident's answer.
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

from .world import SCENARIOS

TOP_K = 3
STOP = {"the", "a", "an", "of", "in", "on", "to", "and", "or", "for", "is", "at", "with", "by", "after", "from"}


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if len(w) > 1 and w not in STOP}


@lru_cache(maxsize=4)
def load(root: Path = SCENARIOS) -> tuple[dict, ...]:
    records = []
    for d in sorted(p for p in Path(root).iterdir() if (p / "expected.json").exists()):
        exp = json.loads((d / "expected.json").read_text())
        alert = json.loads((d / "alert.json").read_text()) if (d / "alert.json").exists() else {}
        rec = {"id": d.name, "family": exp.get("family", d.name), "category": exp["category"],
               "services": exp.get("services", []), "notes": exp.get("notes", ""),
               "fix": ", ".join(exp.get("fix_keywords", [])), "alert": alert.get("title", "")}
        rec["words"] = _words(" ".join([rec["category"].replace("_", " "), " ".join(rec["services"]),
                                        rec["notes"], rec["fix"], rec["alert"]]))
        records.append(rec)
    return tuple(records)


def family_of(scenario_dir: Path) -> str:
    exp = json.loads((Path(scenario_dir) / "expected.json").read_text())
    return exp.get("family", Path(scenario_dir).name)


def search(query: str, exclude: Path | str) -> str:
    """Top past incidents by keyword overlap, never from the excluded scenario's family."""
    exclude = Path(exclude)
    banned = {exclude.name, family_of(exclude)}
    q = _words(query)
    scored = sorted(((len(q & r["words"]), r) for r in load(exclude.parent)
                     if r["id"] not in banned and r["family"] not in banned), key=lambda x: -x[0])
    hits = [r for score, r in scored if score > 0][:TOP_K]
    if not hits:
        return f"No past incidents match '{query}'. Try other symptom words."
    lines = [f"{len(hits)} similar past incident(s). Hints only: confirm with this incident's own tools."]
    for i, r in enumerate(hits, 1):
        lines.append(f"{i}. Alert '{r['alert']}' -> root cause {r['category']} in {', '.join(r['services'])}. "
                     f"{r['notes']} Fix: {r['fix']}.")
    return "\n".join(lines)
