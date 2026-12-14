"""Feedback sensor: deterministic checks on the model's outputs.

Failures are returned as plain sentences and fed back to the model for a
retry. Nothing here calls a model.
"""
from __future__ import annotations

import re

from .schemas import Facts, GOVERNANCE_ROLES, Pack, StaffingPlan

_CLAUSE_TOKEN = re.compile(r"\b([A-Z]\.\d+|\d+\.\d+|\d+)\b")


def _norm(s: str) -> str:
    s = s.replace("**", "").replace("\u2019", "'").replace("\u2013", "-").replace("\u2014", "-")
    s = re.sub(r"[\"“”]", "", s)
    return re.sub(r"\s+", " ", s).strip().lower()


def quote_in_sow(quote: str, sow_text: str) -> bool:
    hay = _norm(sow_text)
    parts = [p for p in re.split(r"\.\.\.|…", quote) if p.strip()]
    return bool(parts) and all(_norm(p).strip(" .,;:") in hay for p in parts)


def _sow_clauses(sow_text: str) -> set[str]:
    found = set()
    for line in sow_text.splitlines():
        m = re.match(r"\s*(?:#+\s*)?(?:Appendix\s+)?([A-Z]\.\d+|\d+\.\d+|\d+)[\s.:]", line)
        if m:
            found.add(m.group(1))
    return found


def clause_exists(clause: str, known: set[str]) -> bool:
    if clause.startswith("rule:"):
        return True
    toks = _CLAUSE_TOKEN.findall(clause)
    return bool(toks) and all(t in known for t in toks)


def check_facts(facts: Facts, sow_text: str) -> list[str]:
    fails: list[str] = []
    known = _sow_clauses(sow_text)
    for kind, items in (("stack", facts.stack), ("workstream", facts.workstreams), ("excluded", facts.excluded)):
        for it in items:
            if not quote_in_sow(it.quote, sow_text):
                fails.append(f"{it.id} ({kind}): quote is not in the SOW word for word: \"{it.quote[:90]}\"")
            if not clause_exists(it.source_clause, known):
                fails.append(f"{it.id} ({kind}): clause '{it.source_clause}' does not exist in the SOW")
    excl = {(_norm(x.quote), x.source_clause) for x in facts.excluded}
    for w in facts.workstreams:
        for xq, xc in excl:
            if w.source_clause == xc and (_norm(w.quote) in xq or xq in _norm(w.quote)):
                fails.append(f"{w.id}: its quote overlaps an excluded item's quote (clause {xc}). If the clause holds both "
                             f"supplier work and excluded work, quote only the supplier part in the workstream and only the "
                             f"excluded part in the exclusion, and keep both; if it is the same work, keep only the exclusion.")
    used = {s for w in facts.workstreams for s in w.stack_ids}
    for s in facts.stack:
        if s.id not in used:
            fails.append(f"{s.id} ({s.name}) is not used by any workstream; link it or remove it")
    if facts.status == "ready" and not facts.stack:
        fails.append("status is ready but no stack was found; if the stack is undecided set status to needs_input")
    return fails


def check_pack(pack: Pack, facts: Facts, plan: StaffingPlan, sow_text: str) -> list[str]:
    fails: list[str] = []
    known = _sow_clauses(sow_text)
    staffed = {r.role_family for r in plan.roles}
    role_ws = {r.role_family: set(r.workstream_ids) for r in plan.roles}
    all_ws = {w.id for w in facts.workstreams}
    stack_ids = {s.id for s in facts.stack}
    ws_stack = {w.id: set(w.stack_ids) for w in facts.workstreams}
    phase_ids = {p.id for p in facts.phases}

    sc_roles = [s.role_family for s in pack.scorecards]
    ob_roles = [o.role_family for o in pack.onboarding]
    for label, roles in (("scorecard", sc_roles), ("onboarding", ob_roles)):
        for r in sorted(staffed - set(roles)):
            fails.append(f"missing {label} for staffed role {r}")
        for r in sorted(set(roles) - staffed):
            fails.append(f"{label} for {r}, which is not in the staffing plan; remove it")
        dups = {r for r in roles if roles.count(r) > 1}
        for r in sorted(dups):
            fails.append(f"more than one {label} for {r}; merge them")

    tested: dict[str, set[str]] = {}
    for sc in pack.scorecards:
        allowed_ws = all_ws if sc.role_family in GOVERNANCE_ROLES else role_ws.get(sc.role_family, set())
        for c in sc.competencies:
            for w in c.workstream_ids:
                if w not in all_ws:
                    fails.append(f"{sc.role_family} / '{c.name}': unknown workstream {w}")
                elif w not in allowed_ws and allowed_ws:
                    fails.append(f"{sc.role_family} / '{c.name}': workstream {w} belongs to another role")
            for s in c.stack_ids:
                if s not in stack_ids:
                    fails.append(f"{sc.role_family} / '{c.name}': unknown stack item {s}")
                tested.setdefault(s, set()).add(sc.role_family)
            if not clause_exists(c.source_clause, known):
                fails.append(f"{sc.role_family} / '{c.name}': clause '{c.source_clause}' does not exist in the SOW")
    for s in facts.stack:
        users = {r.role_family for r in plan.roles if any(s.id in ws_stack.get(w, set()) for w in r.workstream_ids)}
        if s.id not in tested:
            fails.append(f"stack item {s.id} ({s.name}) is not tested by any scorecard")
        elif users and not (tested[s.id] & (users | set(GOVERNANCE_ROLES))):
            fails.append(f"stack item {s.id} ({s.name}) is tested only by {sorted(tested[s.id])}, but used by {sorted(users)}")

    for ob in pack.onboarding:
        mine = role_ws.get(ob.role_family, set())
        for st in ob.steps:
            if st.ref not in phase_ids and st.ref not in mine and not (ob.role_family in GOVERNANCE_ROLES and st.ref in all_ws):
                fails.append(f"{ob.role_family} onboarding {st.when}: ref '{st.ref}' is not a phase or one of this role's workstreams")
    return fails


def main(argv=None):
    """Re-check a run folder after editing it by hand:  python -m kit.check runs/<run> inputs/<sow>.md"""
    import sys
    from pathlib import Path

    from pydantic import ValidationError

    from .schemas import Pack
    from .sizing import size

    argv = argv if argv is not None else sys.argv[1:]
    if len(argv) != 2:
        print("usage: python -m kit.check <run-folder> <sow.md>")
        return 2
    run, sow = Path(argv[0]), Path(argv[1])
    text = sow.read_text(encoding="utf-8")
    try:
        facts = Facts.model_validate_json((run / "facts.json").read_text(encoding="utf-8"))
        pack = Pack.model_validate_json((run / "pack.json").read_text(encoding="utf-8"))
    except ValidationError as e:
        print("FAIL (schema):")
        for err in e.errors()[:10]:
            print("  -", ".".join(map(str, err["loc"])), err["msg"])
        return 1
    fails = check_facts(facts, text) + check_pack(pack, facts, size(facts), text)
    if fails:
        print(f"FAIL: {len(fails)} problem(s)")
        for f in fails:
            print("  -", f)
        return 1
    print("PASS: every check")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
