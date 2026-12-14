"""Append-only decision log (JSONL). Flip-flop detection is deterministic code, never the model."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

STATUSES = ("pending", "confirmed", "rejected", "superseded")


@dataclass
class Decision:
    id: str
    date: str
    call_id: str
    key: str | None
    file: str
    old: str | None
    new: str
    reason: str
    requested_by: str
    confirmed_by: str | None
    status: str
    source_quote: str
    supersedes: str | None = None
    reverts: str | None = None
    commit: str | None = None
    applied: bool = False
    applied_by: str | None = None
    applied_at: str | None = None
    stale_locales: list[str] = field(default_factory=list)


def load(path: Path) -> list[Decision]:
    path = Path(path)
    if not path.exists():
        return []
    return [Decision(**json.loads(line)) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def append(path: Path, d: Decision) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(asdict(d), ensure_ascii=False) + "\n")


def next_id(path: Path) -> str:
    nums = [int(d.id.split("-")[1]) for d in load(path)]
    return f"D-{(max(nums) + 1) if nums else 1:04d}"


def key_history(path: Path, key: str, proposed: str | None = None) -> dict:
    entries = [d for d in load(path) if d.key == key]
    effective = [d for d in entries if d.status != "rejected"]
    current = effective[-1].new if effective else None
    reverts = None
    if proposed is not None and proposed != current:
        norm = proposed.strip().casefold()
        # The decision that moved the text AWAY from the proposed value is the one being undone.
        for d in reversed(effective):
            if d.old and d.old.strip().casefold() == norm:
                reverts = d.id
                break
    return {"key": key, "current": current, "entries": [asdict(d) for d in entries], "reverts": reverts}


def search(path: Path, query: str, since: str | None = None, until: str | None = None) -> list[Decision]:
    words = [w for w in query.casefold().split() if w]
    out = []
    for d in load(path):
        if since and d.date < since or until and d.date > until:
            continue
        hay = " ".join(str(x) for x in (d.key, d.old, d.new, d.reason, d.requested_by, d.confirmed_by,
                                        d.source_quote, d.call_id, d.status)).casefold()
        if all(w in hay for w in words):
            out.append(d)
    return out
