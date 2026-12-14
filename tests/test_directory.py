"""Employee directory at scale (150 synthetic employees) and role-based visibility at every
layer: service (SQL), tool, and UI. Runs on the temporary test database, never data/training.db."""
import json

import pytest
from sqlalchemy import select
from streamlit.testing.v1 import AppTest

from app.agent.tools import TOOLS_BY_ROLE, make_tools
from app.db import session as dbs
from app.db.models import Base, Employee, Role
from app.db.seed import seed
from app.db.synthetic import add_synthetic_employees
from app.security.auth import authenticate
from app.services import employees
from tests.test_ui import V


@pytest.fixture
def big_db():
    """Demo data topped up to 150 employees; restored to the plain demo data afterwards."""
    engine = dbs.get_engine()
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with dbs.session_scope() as s:
        seed(s)
        add_synthetic_employees(s, 150)
    yield
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with dbs.session_scope() as s:
        seed(s)


def user(name):
    with dbs.session_scope() as s:
        return authenticate(s, name, "Demo@123")


def all_codes(s, actor, page_size):
    """Walk every page and collect the codes, in order."""
    codes, page = [], 1
    while True:
        res = employees.search_employees_page(s, actor, page=page, page_size=page_size)
        codes += [e.emp_code for e in res["employees"]]
        if not res["has_more"]:
            return res, codes
        page += 1


# ---------- service: exact totals, no duplicates, nobody skipped ----------
@pytest.mark.parametrize("page_size", [1, 7, 25, 50, 200])
def test_hr_pages_cover_all_150_exactly_once(big_db, page_size):
    with dbs.session_scope() as s:
        hr = user("hr.admin")
        first = employees.search_employees_page(s, hr, page=1, page_size=page_size)
        assert first["total"] == 150 == s.query(Employee).count()
        last, codes = all_codes(s, hr, page_size)
        assert len(codes) == 150 and len(set(codes)) == 150          # nobody twice
        assert set(codes) == {e.emp_code for e in s.query(Employee)}  # nobody skipped
        assert last["has_more"] is False and first["complete"] == (page_size >= 150)


def test_page_numbers_are_clamped_and_empty_results_are_explicit(big_db):
    with dbs.session_scope() as s:
        hr = user("hr.admin")
        res = employees.search_employees_page(s, hr, page=999, page_size=25)
        assert res["page"] == res["pages"] == 6 and res["showing"] == "126-150 of 150"
        none = employees.search_employees_page(s, hr, department="Finance")
        assert none["total"] == 0 and none["employees"] == [] and none["complete"] and none["showing"] == "0 of 0"


def test_manager_sees_only_their_direct_reports_and_themselves(big_db):
    with dbs.session_scope() as s:
        for name, code in (("priya", "E002"), ("suresh", "E003")):
            mgr = user(name)
            me = s.scalar(select(Employee).where(Employee.emp_code == code))
            expected = {e.emp_code for e in s.scalars(select(Employee).where(Employee.manager_id == me.id))} | {code}
            res, codes = all_codes(s, mgr, 25)
            assert set(codes) == expected and res["total"] == len(expected) < 150
        priya_codes = set(all_codes(s, user("priya"), 50)[1])
        suresh_codes = set(all_codes(s, user("suresh"), 50)[1])
        assert not priya_codes & suresh_codes                        # no overlap between teams
        assert "E007" not in priya_codes and "E004" not in suresh_codes


def test_employee_sees_only_themselves_and_gets_no_directory_tool(big_db):
    with dbs.session_scope() as s:
        res, codes = all_codes(s, user("arjun"), 25)
        assert codes == ["E004"] and res["total"] == 1
    assert "search_employees" not in {t.name for t in make_tools(user("arjun"))}
    assert "search_employees" not in TOOLS_BY_ROLE[Role.EMPLOYEE]


def test_department_filter_lists_only_visible_departments(big_db):
    with dbs.session_scope() as s:
        assert employees.visible_departments(s, user("hr.admin")) == ["Engineering", "HR", "QA"]
        assert employees.visible_departments(s, user("suresh")) == ["QA"]
        assert employees.visible_departments(s, user("arjun")) == ["Engineering"]


# ---------- tool: totals for the model, never a silent partial list ----------
def test_tool_reports_exact_total_and_paging_to_the_model(big_db):
    tool = next(t for t in make_tools(user("hr.admin")) if t.name == "search_employees")
    out = json.loads(tool.invoke({}))
    assert out["total"] == 150 and len(out["employees"]) == 25 and out["has_more"] is True
    assert out["complete"] is False and out["shown_to_user_as_table"] is True and out["showing"] == "1-25 of 150"
    last = json.loads(tool.invoke({"page": 3, "page_size": 50}))
    assert last["showing"] == "101-150 of 150" and last["has_more"] is False
    mgr = json.loads(next(t for t in make_tools(user("suresh")) if t.name == "search_employees").invoke({"page_size": 50}))
    assert mgr["total"] == 73 and all(e["department"] == "QA" for e in mgr["employees"])


# ---------- RBAC matrix: every read tool x role x target, enforced below the model ----------
TARGETS = {"self": None, "E004": "Arjun Mehta", "E007": "Lakshmi Iyer", "E001": "Anitha Krishnan"}
ALLOWED = {  # (user, target) -> may this user see the target?
    ("hr.admin", "E004"): True, ("hr.admin", "E007"): True, ("hr.admin", "E001"): True,
    ("priya", "E004"): True, ("priya", "E007"): False, ("priya", "E001"): False,
    ("suresh", "E004"): False, ("suresh", "E007"): True, ("suresh", "E001"): False,
    ("arjun", "E004"): True, ("arjun", "E007"): False, ("arjun", "E001"): False,
}


@pytest.mark.parametrize("username,target", list(ALLOWED))
@pytest.mark.parametrize("tool_name", ["get_employee_details", "get_training_status", "recommend_courses"])
def test_rbac_matrix_for_read_tools(big_db, username, target, tool_name):
    tools = {t.name: t for t in make_tools(user(username))}
    out = tools[tool_name].invoke({"employee": target})
    if ALLOWED[(username, target)]:
        assert not out.startswith("ERROR"), out
    else:
        assert out.startswith("ERROR (not authorized)"), out
        assert "QA201" not in out and "lakshmi" not in out.lower().replace("lakshmi iyer's", "")


@pytest.mark.parametrize("username,target,allowed", [
    ("priya", "E004", True), ("priya", "E007", False), ("suresh", "E004", False), ("hr.admin", "E007", True)])
def test_assign_is_scoped_before_the_confirm_card(big_db, username, target, allowed):
    from tests.test_agent import ScriptedLLM
    from app.agent.graph import build_agent, run_config
    agent = build_agent(user(username), llm=ScriptedLLM(script=[
        ("assign_courses", {"employee": target, "course_names_or_codes": ["AI101"]}), "ok"]))
    out = agent.invoke({"messages": [("user", "assign AI101")]}, run_config(f"rbac-{username}-{target}"))
    assert bool(out.get("__interrupt__")) is allowed  # a blocked user never even sees a Confirm card


# ---------- UI: backend-driven table, "Showing X of Y", paging ----------
def test_hr_employees_page_shows_150_with_paging_and_search(big_db):
    at = AppTest.from_file(V + "employees.py", default_timeout=30)
    at.session_state["user"] = user("hr.admin")
    at.run()
    assert not at.exception
    assert any(c.value == "Showing 1-25 of 150 employees · page 1 of 6" for c in at.caption)
    assert len(at.dataframe[0].value) == 25
    next(b for b in at.button if b.label == "Next").click().run()
    assert any(c.value == "Showing 26-50 of 150 employees · page 2 of 6" for c in at.caption)
    at.selectbox(key="emp-dir-size").set_value(100).run()
    assert any(c.value.startswith("Showing 1-100 of 150") for c in at.caption)
    at.text_input(key="emp-dir-q").input("Test Person 14").run()   # 140..149 + 14x? -> 140-149
    assert any(c.value == "Showing all 10 of 10 employees" for c in at.caption)
    at.text_input(key="emp-dir-q").input("").run()
    at.selectbox(key="emp-dir-dept").set_value("QA").run()
    with dbs.session_scope() as s:
        qa = s.query(Employee).filter(Employee.department == "QA").count()
    assert any(c.value == f"Showing all {qa} of {qa} employees" for c in at.caption)


def test_chat_shows_the_backend_table_under_an_employee_search(big_db):
    from app.agent.graph import build_agent
    from tests.test_agent import ScriptedLLM
    for name, expected in (("hr.admin", "Showing 1-25 of 150 employees · page 1 of 6"),
                           ("suresh", "Showing 1-25 of 73 employees · page 1 of 3")):
        u = user(name)
        at = AppTest.from_file(V + "chat.py", default_timeout=30)
        at.session_state["user"] = u
        at.session_state["agent"] = build_agent(u, llm=ScriptedLLM(script=[
            ("search_employees", {}), "There are employees; the table above lists them all."]))
        at.session_state["agent_user"], at.session_state["thread_id"] = u.user_id, f"dir-{name}"
        at.run()
        at.chat_input[0].set_value("Show all employees").run()
        assert not at.exception, at.exception
        assert any(c.value == expected for c in at.caption), [c.value for c in at.caption]


def test_tool_reports_department_counts_for_the_whole_result(big_db):
    out = json.loads(next(t for t in make_tools(user("hr.admin")) if t.name == "search_employees").invoke({}))
    assert out["by_department"] == {"Engineering": 76, "HR": 1, "QA": 73} and sum(out["by_department"].values()) == 150
    mgr = json.loads(next(t for t in make_tools(user("priya")) if t.name == "search_employees").invoke({}))
    assert mgr["by_department"] == {"Engineering": 76}
