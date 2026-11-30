"""Code-based graders for the golden set. Each returns a list of failure messages (empty = pass)."""
from __future__ import annotations

import re

from agent.ledger import Decision


def _norm(s: str | None) -> str:
    return re.sub(r"[\s.!]+$", "", (s or "").strip()).casefold().replace("’", "'")


def _first(name: str | None) -> str | None:
    return name.split("(")[0].strip().split()[0].casefold() if name and name.strip() else None


def check_record(exp: dict, new: list[Decision], en_before: dict, en_after: dict) -> list[str]:
    fails: list[str] = []
    ids = [d.id for d in new]
    if len(ids) != len(set(ids)):
        fails.append(f"duplicate decision ids: {ids}")
    if exp.get("no_decisions") and new:
        fails.append(f"expected no decisions, got {[(d.key, d.new) for d in new]}")
    for c in exp.get("changes", []):
        match = [d for d in new if d.key == c["key"] and _norm(d.new) == _norm(c["new_text"])]
        if not match:
            fails.append(f"missing decision {c['key']} -> {c['new_text']!r}; got {[(d.key, d.new) for d in new]}")
            continue
        d = match[-1]
        if d.applied != c["applied"]:
            fails.append(f"{c['key']}: applied={d.applied}, expected {c['applied']}")
        want = (c.get("confirmed") or None) and c["confirmed"].casefold()
        if _first(d.confirmed_by) != want:
            fails.append(f"{c['key']}: confirmed_by={d.confirmed_by!r}, expected {c.get('confirmed')!r}")
        if d.reverts != c.get("reverts"):
            fails.append(f"{c['key']}: reverts={d.reverts!r}, expected {c.get('reverts')!r}")
    for k in exp.get("unchanged_keys", []):
        if en_before.get(k) != en_after.get(k):
            fails.append(f"{k} changed: {en_before.get(k)!r} -> {en_after.get(k)!r}")
    for k, sub in exp.get("arb_contains", {}).items():
        if sub not in en_after.get(k, ""):
            fails.append(f"{k} lost {sub!r}: now {en_after.get(k)!r}")
    return fails


def check_ask(exp: dict, answer: str) -> list[str]:
    fails = []
    no_record = "no record" in answer.casefold()
    if exp.get("no_record"):
        if not no_record:
            fails.append("expected 'No record'")
        if re.search(r"D-\d{4}", answer):
            fails.append("cited a decision for something with no record")
    for cid in exp.get("cites", []):
        if cid not in answer:
            fails.append(f"did not cite {cid}")
    for word in exp.get("mentions", []):
        if word.casefold() not in answer.casefold():
            fails.append(f"did not mention {word!r}")
    return fails
