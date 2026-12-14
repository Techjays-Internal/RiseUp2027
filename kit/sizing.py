"""Stage 2: turn extracted facts into a staffing plan with fixed rules.

No model call. Every FTE figure, date and budget number on the final pack
comes from here, so the same facts always give the same plan.
"""
from __future__ import annotations

import datetime as dt
import json
import math
from collections import defaultdict
from pathlib import Path

from .schemas import Facts, GOVERNANCE_ROLES, RolePhaseLoad, StaffedRole, StaffingPlan

RULES_PATH = Path(__file__).parent / "rules" / "sizing_rules.json"


def load_rules(path: Path = RULES_PATH) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _round_up(x: float, step: float) -> float:
    return math.ceil(round(x / step, 6)) * step


def week_start(start: dt.date, week: int) -> dt.date:
    return start + dt.timedelta(days=7 * (week - 1))


def week_end(start: dt.date, week: int) -> dt.date:
    return week_start(start, week) + dt.timedelta(days=4)


def size(facts: Facts, rules: dict | None = None) -> StaffingPlan:
    rules = rules or load_rules()
    step = rules["round_fte_up_to"]
    applied: list[str] = []
    phases = {p.id: p for p in facts.phases}
    order = [p.id for p in sorted(facts.phases, key=lambda p: p.start_week)]
    weeks = {pid: phases[pid].end_week - phases[pid].start_week + 1 for pid in order}

    # 1. workstream load per role per phase
    raw: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    ws_by_role: dict[str, list] = defaultdict(list)
    for w in facts.workstreams:
        if w.role_family in GOVERNANCE_ROLES:
            ws_by_role[w.role_family].append(w)
            continue
        for pid in w.phases:
            raw[w.role_family][pid] += rules["fte_per_workstream"][w.complexity]
        ws_by_role[w.role_family].append(w)
    applied.append(f"FTE per workstream by complexity {rules['fte_per_workstream']}, summed per phase, rounded up to {step}")

    load: dict[str, dict[str, float]] = {r: {p: _round_up(v, step) for p, v in ph.items() if v > 0} for r, ph in raw.items()}

    # 2. QA floor: one QA per N developers in any phase with developers
    n = rules["qa_ratio_developers_per_qa"]
    for pid in order:
        devs = sum(load.get(r, {}).get(pid, 0) for r in rules["developer_roles"])
        if devs > 0:
            floor = _round_up(devs / n, step)
            if load.get("qa_engineer", {}).get(pid, 0) < floor:
                load.setdefault("qa_engineer", {})[pid] = floor
    applied.append(f"QA floor: 1 QA per {n} developer FTE in every phase with developers")

    # 3. governance
    team_peak = max((sum(load[r].get(p, 0) for r in load) for p in order), default=0)
    load["tech_lead"] = {p: rules["tech_lead_fte_every_phase"] for p in order}
    dm_fte = rules["delivery_manager_fte"]["team_up_to_5" if team_peak <= 5 else "team_above_5"]
    load["delivery_manager"] = {p: dm_fte for p in order}
    applied.append(f"Tech lead {rules['tech_lead_fte_every_phase']} FTE in every phase; delivery manager {dm_fte} FTE (delivery team peak {team_peak} FTE)")

    # 4. roles, seniority, dates
    roles: list[StaffedRole] = []
    for role, per_phase in load.items():
        active = [p for p in order if per_phase.get(p, 0) > 0]
        if not active:
            continue
        wss = ws_by_role.get(role, [])
        if role == "tech_lead":
            seniority = "lead"
        elif role == "delivery_manager" or role in rules["always_senior_roles"] or any(w.complexity == "L" for w in wss):
            seniority = "senior"
        else:
            seniority = "mid"
        start = week_start(facts.start_date, phases[active[0]].start_week)
        end = week_end(facts.start_date, phases[active[-1]].end_week)
        pw = sum(per_phase[p] * weeks[p] for p in active)
        clauses = sorted({w.source_clause for w in wss})
        if role == "qa_engineer" and not wss:
            clauses = ["rule: QA floor"]
        if role in GOVERNANCE_ROLES and not clauses:
            clauses = ["rule: governance"]
        roles.append(StaffedRole(
            role_family=role,
            seniority=seniority,
            loads=[RolePhaseLoad(phase=p, fte=per_phase[p]) for p in active],
            start_date=start,
            end_date=end,
            interview_by=start - dt.timedelta(weeks=rules["hiring_lead_time_weeks"]),
            workstream_ids=[w.id for w in wss],
            source_clauses=clauses,
            person_weeks=round(pw, 2),
        ))
    applied.append(f"Seniority: lead for tech lead; senior for delivery manager, {rules['always_senior_roles']} and any role with an L workstream; else mid")
    applied.append(f"Interview-by date = role start minus {rules['hiring_lead_time_weeks']} weeks")
    rank = {r: i for i, r in enumerate(["delivery_manager", "tech_lead"])}
    roles.sort(key=lambda r: (rank.get(r.role_family, 9), r.start_date, r.role_family))

    # 5. totals and budget
    total = round(sum(r.person_weeks for r in roles), 2)
    per_phase_total = {p: sum(r_.fte for r in roles for r_ in r.loads if r_.phase == p) for p in order}
    peak_phase = max(order, key=lambda p: per_phase_total[p])
    budget_pw = round(facts.budget_hours / facts.hours_per_person_week, 2) if facts.budget_hours else None
    variance = flag = None
    if budget_pw:
        variance = round((total - budget_pw) / budget_pw * 100, 1)
        if variance > rules["budget_over_flag_pct"]:
            flag = f"Plan is {variance}% over the SOW estimate: trim scope or raise a change request before kickoff."
        elif variance < rules["budget_under_flag_pct"]:
            flag = f"Plan is {abs(variance)}% under the SOW estimate: check for work the extraction missed."
        applied.append(f"Budget check: flag above +{rules['budget_over_flag_pct']}% or below {rules['budget_under_flag_pct']}%")

    return StaffingPlan(
        sow_id=facts.sow_id,
        status=facts.status,
        phases=[{
            "id": p, "name": phases[p].name, "weeks": f"{phases[p].start_week}-{phases[p].end_week}",
            "start": week_start(facts.start_date, phases[p].start_week).isoformat(),
            "end": week_end(facts.start_date, phases[p].end_week).isoformat(),
            "milestone": phases[p].milestone, "team_fte": per_phase_total[p],
        } for p in order],
        roles=roles,
        total_person_weeks=total,
        budget_person_weeks=budget_pw,
        budget_variance_pct=variance,
        budget_flag=flag,
        peak_phase=peak_phase,
        peak_fte=per_phase_total[peak_phase],
        rules_applied=applied,
    )
