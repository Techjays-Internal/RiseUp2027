"""Memory: a searchable record of past incidents, built from the other scenarios' answer keys.

The agent sees earlier incidents (alert, root cause, service, fix) as hints for what to check.
The current scenario, and every scenario of the same family (variants of one planted fault),
are always excluded, so memory can never hand the agent this incident's answer. Only the
tuning split counts as "past": held-out answer keys never enter memory, so a held-out run can't
be helped by another held-out case's answer.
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
        exp, alert = _read(d / "expected.json"), _read(d / "alert.json")
        if not isinstance(exp, dict) or "category" not in exp:
            continue  # an unreadable answer key is skipped, not fatal
        if exp.get("split", "tuning") != "tuning":
            continue  # held-out incidents are not part of the past
        alert = alert if isinstance(alert, dict) else {}
        rec = {"id": d.name, "family": exp.get("family", d.name), "category": exp["category"],
               "services": exp.get("services", []), "notes": exp.get("notes", ""),
               "fix": ", ".join(exp.get("fix_keywords", [])), "alert": alert.get("title", "")}
        rec["words"] = _words(" ".join([rec["category"].replace("_", " "), " ".join(rec["services"]),
                                        rec["notes"], rec["fix"], rec["alert"]]))
        records.append(rec)
    return tuple(records)


def _read(path: Path):
    try:
        return json.loads(path.read_text())
    except (OSError, json.JSONDecodeError, UnicodeDecodeError):
        return None


def family_of(scenario_dir: Path) -> str:
    exp = _read(Path(scenario_dir) / "expected.json")
    return exp.get("family", Path(scenario_dir).name) if isinstance(exp, dict) else Path(scenario_dir).name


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
