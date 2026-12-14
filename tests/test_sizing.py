"""No-AI tests for the sizing rules on a small hand-made SOW fact set."""
import datetime as dt

from kit.schemas import Facts
from kit.sizing import size

BASE = {
    "sow_id": "t", "project_name": "T", "start_date": "2027-01-04", "budget_hours": 1400, "status": "ready",
    "phases": [{"id": "P1", "name": "Setup", "start_week": 1, "end_week": 2, "milestone": ""},
               {"id": "P2", "name": "Build", "start_week": 3, "end_week": 10, "milestone": ""}],
    "stack": [{"id": "S1", "name": "React", "area": "frontend", "source_clause": "2.1", "quote": "a web app in React and TypeScript"}],
    "workstreams": [
        {"id": "W1", "title": "Web", "role_family": "frontend_engineer", "complexity": "L", "phases": ["P2"], "stack_ids": ["S1"], "source_clause": "2.1", "quote": "a web app in React and TypeScript"},
        {"id": "W2", "title": "API", "role_family": "backend_engineer", "complexity": "M", "phases": ["P2"], "stack_ids": [], "source_clause": "2.2", "quote": "an API that serves the web app"},
        {"id": "W3", "title": "Config", "role_family": "backend_engineer", "complexity": "S", "phases": ["P2"], "stack_ids": [], "source_clause": "2.3", "quote": "configure the sign in for the app"},
    ],
}


def plan():
    return size(Facts.model_validate(BASE))


def roles(p):
    return {r.role_family: r for r in p.roles}


def test_loads_and_rounding():
    r = roles(plan())
    assert {l.phase: l.fte for l in r["frontend_engineer"].loads} == {"P2": 1.5}
    assert {l.phase: l.fte for l in r["backend_engineer"].loads} == {"P2": 1.25}


def test_qa_floor_one_per_four_devs():
    r = roles(plan())
    assert {l.phase: l.fte for l in r["qa_engineer"].loads} == {"P2": 0.75}  # 2.75 devs / 4 = 0.69 -> 0.75


def test_governance_every_phase():
    r = roles(plan())
    assert [l.phase for l in r["tech_lead"].loads] == ["P1", "P2"]
    assert r["delivery_manager"].loads[0].fte == 0.5  # team peak 3.5 FTE <= 5


def test_seniority_and_dates():
    r = roles(plan())
    assert r["frontend_engineer"].seniority == "senior"  # has an L workstream
    assert r["backend_engineer"].seniority == "mid"
    assert r["frontend_engineer"].start_date == dt.date(2027, 1, 18)
    assert r["frontend_engineer"].interview_by == dt.date(2026, 12, 28)
    assert r["frontend_engineer"].end_date == dt.date(2027, 3, 12)


def test_budget_variance():
    p = plan()
    assert p.budget_person_weeks == 35
    assert p.total_person_weeks == sum(r.person_weeks for r in p.roles)
    assert p.budget_variance_pct == round((p.total_person_weeks - 35) / 35 * 100, 1)
    assert p.budget_flag and "over" in p.budget_flag


def test_same_facts_same_plan():
    assert plan().model_dump() == plan().model_dump()
