"""Stage 4: render the approved-for-review pack as Markdown. Pure code."""
from __future__ import annotations

import datetime as dt

from .schemas import Facts, Pack, StaffingPlan

ROLE_LABEL = {
    "delivery_manager": "Delivery manager", "tech_lead": "Tech lead", "frontend_engineer": "Frontend engineer",
    "backend_engineer": "Backend engineer", "mobile_engineer": "Mobile engineer",
    "integration_engineer": "Integration engineer", "data_engineer": "Data engineer", "qa_engineer": "QA engineer",
    "security_engineer": "Security engineer", "devops_engineer": "DevOps engineer", "ux_designer": "UX designer",
    "ml_engineer": "ML engineer", "bi_analyst": "BI analyst", "platform_admin": "Platform admin",
}
STEP_OFFSET = {"day_1": 0, "week_1": 4, "week_2": 11, "day_30": 29}
STEP_LABEL = {"day_1": "Day 1", "week_1": "End of week 1", "week_2": "End of week 2", "day_30": "Day 30"}


def _d(x) -> str:
    if isinstance(x, str):
        x = dt.date.fromisoformat(x)
    return x.strftime("%a %d %b %Y")


def _fte(x: float) -> str:
    return f"{x:g}"


def render(facts: Facts, plan: StaffingPlan, pack: Pack | None, meta: dict) -> str:
    L: list[str] = []
    L.append(f"# Team-sizing pack: {facts.project_name}")
    L.append("")
    L.append(f"SOW `{facts.sow_id}` · project start {_d(facts.start_date)} · generated {meta.get('generated', '')} · model `{meta.get('model', '')}`")
    L.append("")
    if plan.status == "needs_input":
        L.append("> **Status: NEEDS INPUT.** The SOW leaves key choices open. The plan below is provisional and the scorecards are technology-neutral. Answer the open questions, update the SOW facts and run again before hiring.")
    else:
        L.append("> **Status: READY FOR REVIEW.** Numbers and dates come from fixed rules in `kit/rules/sizing_rules.json`; the delivery manager approves before anything is shared.")
    L.append("")

    L.append("## Summary")
    L.append("")
    L.append(f"- Total effort: **{_fte(plan.total_person_weeks)} person-weeks**" + (
        f" against the SOW estimate of {_fte(plan.budget_person_weeks)} ({plan.budget_variance_pct:+g}%)." if plan.budget_person_weeks else " (the SOW gives no estimate)."))
    if plan.budget_flag:
        L.append(f"- **Budget flag:** {plan.budget_flag}")
    L.append(f"- Peak: **{_fte(plan.peak_fte)} FTE** in {plan.peak_phase}.")
    L.append(f"- Roles to fill: {len(plan.roles)}. Not staffed on purpose: {len(facts.excluded)} items (see below).")
    L.append("")

    today = dt.date.fromisoformat(meta["today"]) if meta.get("today") else dt.date.today()
    late = [r for r in plan.roles if r.interview_by < today]
    if late:
        L.insert(L.index("## Summary") + 2, f"- **Hiring flag:** {len(late)} role(s) have an interview-by date before today ({_d(today)}): fill them from the bench or by internal transfer, or move the start date. Marked ⚠ below.")
    phase_ids = [p["id"] for p in plan.phases]
    L.append("## Staffing plan")
    L.append("")
    L.append("| Role | Seniority | " + " | ".join(f"{p['id']} ({p['weeks']})" for p in plan.phases) + " | Person-weeks | Starts | Interview by | Why (SOW clause) |")
    L.append("|---|---|" + "---|" * len(phase_ids) + "---|---|---|---|")
    for r in plan.roles:
        loads = {x.phase: x.fte for x in r.loads}
        cells = " | ".join(_fte(loads[p]) if p in loads else "·" for p in phase_ids)
        L.append(f"| {ROLE_LABEL[r.role_family]} | {r.seniority} | {cells} | {_fte(r.person_weeks)} | {_d(r.start_date)} | {_d(r.interview_by)}{' ⚠' if r.interview_by < today else ''} | {', '.join(r.source_clauses)} |")
    L.append("| **Team FTE** | | " + " | ".join(f"**{_fte(p['team_fte'])}**" for p in plan.phases) + f" | **{_fte(plan.total_person_weeks)}** | | | |")
    L.append("")
    L.append("Phases: " + "; ".join(f"{p['id']} {p['name']} ({_d(p['start'])} to {_d(p['end'])})" for p in plan.phases) + ".")
    L.append("")

    if facts.excluded:
        L.append("## Not staffed, on purpose")
        L.append("")
        L.append("| Item | Would need | Why not | Clause |")
        L.append("|---|---|---|---|")
        for x in facts.excluded:
            L.append(f"| {x.item} | {ROLE_LABEL.get(x.would_need_role or '', '-')} | {x.reason.replace('_', ' ')} | {x.source_clause} |")
        L.append("")

    if facts.open_questions:
        L.append("## Open questions for the client")
        L.append("")
        for q in facts.open_questions:
            blocks = f" (blocks: {', '.join(ROLE_LABEL[b] for b in q.blocks)})" if q.blocks else ""
            L.append(f"- **{q.topic}:** {q.question}{blocks}")
        L.append("")

    L.append("## Workstreams found in the SOW")
    L.append("")
    stack = {s.id: s.name for s in facts.stack}
    for w in facts.workstreams:
        st = f" · stack: {', '.join(stack[s] for s in w.stack_ids)}" if w.stack_ids else ""
        L.append(f"- **{w.id} {w.title}** ({ROLE_LABEL[w.role_family]}, {w.complexity}, {', '.join(w.phases)}) · clause {w.source_clause}{st}  \n  > {w.quote}")
    L.append("")

    if pack:
        starts = {r.role_family: r.start_date for r in plan.roles}
        L.append("## Interview scorecards")
        L.append("")
        L.append("Score each competency 1 to 4 against the anchors. Must-haves scored below 3 end the process for this project.")
        L.append("")
        for sc in pack.scorecards:
            L.append(f"### {ROLE_LABEL[sc.role_family]}")
            L.append("")
            for c in sc.competencies:
                tag = "MUST" if c.must_have else "nice"
                st = f" · tests {', '.join(stack.get(s, s) for s in c.stack_ids)}" if c.stack_ids else ""
                L.append(f"**{c.name}** [{tag}] · clause {c.source_clause}{st}")
                L.append("")
                L.append(f"Question: {c.question}")
                L.append("")
                L.append("| 1 does not meet | 2 partly | 3 meets | 4 exceeds |")
                L.append("|---|---|---|---|")
                L.append(f"| {c.anchors.one} | {c.anchors.two} | {c.anchors.three} | {c.anchors.four} |")
                L.append("")
            L.append("Red flags: " + "; ".join(sc.red_flags))
            L.append("")

        L.append("## Onboarding milestones")
        L.append("")
        for ob in pack.onboarding:
            s0 = starts[ob.role_family]
            L.append(f"### {ROLE_LABEL[ob.role_family]} (starts {_d(s0)})")
            L.append("")
            L.append("| When | Date | Outcome | Evidence it is done | Serves |")
            L.append("|---|---|---|---|---|")
            for st in sorted(ob.steps, key=lambda s: STEP_OFFSET[s.when]):
                L.append(f"| {STEP_LABEL[st.when]} | {_d(s0 + dt.timedelta(days=STEP_OFFSET[st.when]))} | {st.outcome} | {st.evidence_of_done} | {st.ref} |")
            L.append("")

    L.append("## Rules applied")
    L.append("")
    for r in plan.rules_applied:
        L.append(f"- {r}")
    L.append("")
    L.append("## Approval")
    L.append("")
    L.append("Checked against the SOW and approved for hiring by: ____________________ (delivery manager) · date: __________")
    L.append("")
    return "\n".join(L)
