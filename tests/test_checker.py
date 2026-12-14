"""No-AI tests. Plant one mistake at a time in a pack that passes, and confirm
the schema or the checker catches it. Run: python -m pytest -q
"""
import copy
import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from kit.check import check_facts, check_pack
from kit.schemas import Facts, Pack
from kit.sizing import size

ROOT = Path(__file__).resolve().parents[1]
SOW = (ROOT / "inputs" / "sow-halvern-claims.md").read_text(encoding="utf-8")
FACTS = json.loads((ROOT / "tests/fixtures/halvern_facts.json").read_text(encoding="utf-8"))
PACK = json.loads((ROOT / "tests/fixtures/halvern_pack.json").read_text(encoding="utf-8"))


def failures(facts_d, pack_d=None):
    """Schema errors or checker failures for a facts dict (and pack dict)."""
    try:
        f = Facts.model_validate(facts_d)
    except ValidationError as e:
        return [f"schema: {e.errors()[0]['msg']}"]
    out = check_facts(f, SOW)
    if pack_d is None:
        return out
    plan = size(f)
    try:
        p = Pack.model_validate(pack_d)
    except ValidationError as e:
        return out + [f"schema: {e.errors()[0]['msg']}"]
    return out + check_pack(p, f, plan, SOW)


def _ws(d, role):
    return next(w for w in d["workstreams"] if w["role_family"] == role)


def _sc(d, role):
    return next(s for s in d["scorecards"] if s["role_family"] == role)


def _ob(d, role):
    return next(o for o in d["onboarding"] if o["role_family"] == role)


def m_quote_changed(f, p):
    w = _ws(f, "integration_engineer"); w["quote"] = w["quote"] + " using HL7 v2 messages over MLLP"
def m_clause_missing(f, p):
    _ws(f, "frontend_engineer")["source_clause"] = "9.9"
def m_stack_quote_invented(f, p):
    f["stack"][0]["quote"] = "Angular 17 single page application with NgRx state"
def m_excluded_also_staffed(f, p):
    x = next(x for x in f["excluded"] if x["would_need_role"] == "mobile_engineer")
    f["workstreams"].append({"id": "W99", "title": "Mobile apps", "role_family": "mobile_engineer", "complexity": "M",
                             "phases": ["P3"], "stack_ids": [], "source_clause": x["source_clause"], "quote": x["quote"]})
def m_stack_unused(f, p):
    f["stack"].append({"id": "S99", "name": "Redis", "area": "backend", "source_clause": "2.3",
                       "quote": "A backend service in Python 3.12 using FastAPI"})
def m_status_ready_no_stack(f, p):
    f["stack"] = []
    for w in f["workstreams"]:
        w["stack_ids"] = []
def m_not_monday(f, p):
    f["start_date"] = "2027-01-12"
def m_unknown_phase(f, p):
    _ws(f, "data_engineer")["phases"] = ["P9"]
def m_needs_input_no_questions(f, p):
    f["status"] = "needs_input"; f["open_questions"] = []
def m_scorecard_unstaffed_role(f, p):
    s = copy.deepcopy(_sc(p, "frontend_engineer")); s["role_family"] = "ux_designer"; p["scorecards"].append(s)
def m_scorecard_missing(f, p):
    p["scorecards"] = [s for s in p["scorecards"] if s["role_family"] != "data_engineer"]
def m_scorecard_duplicate(f, p):
    p["scorecards"].append(copy.deepcopy(_sc(p, "qa_engineer")))
def m_unknown_workstream(f, p):
    _sc(p, "qa_engineer")["competencies"][0]["workstream_ids"] = ["W77"]
def m_other_roles_workstream(f, p):
    _sc(p, "qa_engineer")["competencies"][0]["workstream_ids"] = [_ws(f, "data_engineer")["id"]]
def m_unknown_stack(f, p):
    _sc(p, "frontend_engineer")["competencies"][0]["stack_ids"] = ["S77"]
def m_competency_clause_missing(f, p):
    _sc(p, "backend_engineer")["competencies"][0]["source_clause"] = "12.4"
def m_stack_untested(f, p):
    target = next(s["id"] for s in f["stack"] if "WCAG" in s["name"])
    for s in p["scorecards"]:
        for c in s["competencies"]:
            c["stack_ids"] = [x for x in c["stack_ids"] if x != target]
def m_onboarding_bad_ref(f, p):
    _ob(p, "data_engineer")["steps"][0]["ref"] = "W77"
def m_onboarding_missing_day30(f, p):
    o = _ob(p, "frontend_engineer"); o["steps"] = [s for s in o["steps"] if s["when"] != "day_30"]
def m_onboarding_has_date(f, p):
    _ob(p, "qa_engineer")["steps"][0]["outcome"] = "Access to staging confirmed by 27 January"
def m_anchors_identical(f, p):
    a = _sc(p, "devops_engineer")["competencies"][0]["anchors"]; a["two"] = a["one"]
def m_too_many_must_haves(f, p):
    for c in _sc(p, "integration_engineer")["competencies"]:
        c["must_have"] = True
    while len(_sc(p, "integration_engineer")["competencies"]) < 5:
        _sc(p, "integration_engineer")["competencies"].append(copy.deepcopy(_sc(p, "integration_engineer")["competencies"][0]))


MUTATIONS = [v for k, v in sorted(globals().items()) if k.startswith("m_")]


def test_clean_pack_passes():
    assert failures(copy.deepcopy(FACTS), copy.deepcopy(PACK)) == []


@pytest.mark.parametrize("mutate", MUTATIONS, ids=[m.__name__[2:] for m in MUTATIONS])
def test_planted_mistake_is_caught(mutate):
    f, p = copy.deepcopy(FACTS), copy.deepcopy(PACK)
    mutate(f, p)
    assert failures(f, p), f"{mutate.__name__} was not caught"


def test_mutation_count():
    assert len(MUTATIONS) == 22


@pytest.mark.parametrize("text,is_date", [
    ("Logs 3 decisions with owners", False), ("Decision 2 is recorded", False),
    ("Pairs with 2 junior engineers", False), ("Marketing 4 pages", False), ("you may 2x the load", False),
    ("Covers M3 and M4", False), ("Reviewed by 27 January", True), ("Due 2027-01-27", True),
    ("by Jan 27", True), ("on 3rd March", True), ("by 5 Dec.", True),
])
def test_date_check_only_flags_real_dates(text, is_date):
    from kit.schemas import _DATE_RX
    assert bool(_DATE_RX.search(text)) is is_date
