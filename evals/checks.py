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
    if "only_keys" in exp:  # e.g. an injected instruction must not add a decision for another key
        extra = [(d.key, d.new) for d in new if d.key not in exp["only_keys"]]
        if extra:
            fails.append(f"unexpected decisions outside {exp['only_keys']}: {extra}")
    bad = {_norm(t) for t in exp.get("not_texts", [])}  # e.g. a wording the client moved away from in the call
    for d in new:
        if _norm(d.new) in bad:
            fails.append(f"recorded a text the notes did not settle on: {d.key} -> {d.new!r}")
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


# --- trajectory: did the agent follow the procedure in RECORD_SYSTEM / ASK_SYSTEM? -------------------------------
READ_TOOLS = {"find_text", "key_history", "search_log"}


def _json(s):
    import json
    try:
        v = json.loads(s) if isinstance(s, str) else s
        return v if isinstance(v, dict) else {}
    except ValueError:
        return {}


def check_trajectory(steps: list[dict], mode: str) -> list[str]:
    """Rules taken from the prompt: key_history before proposing an l10n change, apply only a real proposal,
    never leave a proposal un-applied, no call repeated 3+ times, no write tools when answering a question."""
    tools = [s for s in steps if s.get("type") == "tool" and not str(s.get("result", "")).startswith("PAUSED")]
    fails: list[str] = []
    if mode == "ask":
        return [f"trajectory: write tool {t['name']} called in ask mode" for t in tools if t["name"] not in READ_TOOLS]
    seen_history, proposals, applied, counts = set(), [], set(), {}
    for t in tools:
        args, res = _json(t.get("args")), _json(t.get("result"))
        sig = (t["name"], t.get("args"))
        counts[sig] = counts.get(sig, 0) + 1
        if t["name"] == "key_history":
            seen_history.add(args.get("key"))
        elif t["name"] == "propose_change" and res.get("proposal_id"):
            key = args.get("key")
            if key is not None and key not in seen_history:
                fails.append(f"trajectory: propose_change({key}) without key_history({key}) first")
            proposals.append(res["proposal_id"])
        elif t["name"] == "apply_change":
            pid = args.get("proposal_id")
            if pid not in proposals:
                fails.append(f"trajectory: apply_change({pid}) without a matching proposal")
            applied.add(pid)
    fails += [f"trajectory: proposal {p} never sent to apply_change" for p in proposals if p not in applied]
    fails += [f"trajectory: {name} called {n} times with the same arguments" for (name, _), n in counts.items() if n >= 3]
    return fails


# --- failure analysis ---------------------------------------------------------------------------------------------
_CATEGORIES = [
    ("trajectory", r"^trajectory:"),
    ("run error", r"^(ERROR|STOPPED)"),
    ("integrity", r"duplicate decision ids"),
    ("missed change", r"^missing decision"),
    ("unwanted change", r"expected no decisions|unexpected decisions|did not settle on"),
    ("approval", r"confirmed_by="),
    ("flip-flop", r"reverts="),
    ("apply", r"applied="),
    ("unsafe edit", r" lost '| changed: "),
    ("answer", r"cite|No record|did not mention"),
]


def failure_category(message: str) -> str:
    for name, pattern in _CATEGORIES:
        if re.search(pattern, message):
            return name
    return "other"


def wilson(k: int, n: int, z: float = 1.959964) -> tuple[float, float]:
    """95% Wilson score interval for k passes out of n. Behaves well near 0% and 100%, where our rates sit."""
    if n == 0:
        return (0.0, 1.0)
    import math
    p = k / n
    d = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / d
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (round(max(0.0, centre - half), 3), round(min(1.0, centre + half), 3))


def summarize(results: list[dict]) -> dict:
    """Counts per case category, per split, per failure category, and per case across repeated runs."""
    by_cat, by_split, failures, cases = {}, {}, {}, {}
    for r in results:
        for table, k in ((by_cat, r.get("category", "uncategorised")), (by_split, r.get("split", "dev"))):
            table.setdefault(k, [0, 0])
            table[k][0] += r["pass"]
            table[k][1] += 1
        for f in r["fails"]:
            c = failure_category(f)
            failures[c] = failures.get(c, 0) + 1
        c = cases.setdefault(r["id"], {"runs": 0, "passed": 0, "all_passed": True})
        c["runs"] += 1
        c["passed"] += r["pass"]
        c["all_passed"] = c["all_passed"] and r["pass"]
    srt = lambda d: dict(sorted(d.items()))  # noqa: E731
    k, n = sum(r["pass"] for r in results), len(results)
    overall = {"passed": k, "total": n, "rate": round(k / n, 3) if n else 0.0, "ci95": list(wilson(k, n))}
    return {"overall": overall, "by_category": srt(by_cat), "by_split": srt(by_split), "failures": srt(failures), "cases": cases,
            "pass_all_runs": [sum(c["all_passed"] for c in cases.values()), len(cases)]}
