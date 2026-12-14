import pytest

from app.db.models import AssignmentStatus
from app.security.auth import authenticate
from app.security.rbac import PermissionDenied
from app.services import courses, employees, training
from app.services.employees import EmployeeDraft
from app.services.errors import ValidationFailed


@pytest.fixture
def hr(db): return authenticate(db, "hr.admin", "Demo@123")
@pytest.fixture
def priya(db): return authenticate(db, "priya", "Demo@123")
@pytest.fixture
def arjun(db): return authenticate(db, "arjun", "Demo@123")


# --- employee scoping ---
def test_search_scope_by_role(db, hr, priya, arjun):
    assert len(employees.search_employees(db, hr)) == 9
    names = {e.full_name for e in employees.search_employees(db, priya)}
    assert "Arjun Mehta" in names and "Lakshmi Iyer" not in names
    assert [e.full_name for e in employees.search_employees(db, arjun)] == ["Arjun Mehta"]


def test_manager_cannot_view_other_team(db, priya):
    with pytest.raises(PermissionDenied):
        employees.get_employee(db, priya, "Lakshmi")


def test_employee_cannot_view_others(db, arjun):
    with pytest.raises(PermissionDenied):
        employees.get_employee(db, arjun, "Divya Menon")
    assert employees.get_employee(db, arjun, "Arjun").emp_code == "E004"


# --- creation ---
def test_create_employee_flow(db, hr):
    draft = EmployeeDraft(full_name="Raj Kumar", designation="Java Developer",
                          department="Engineering", manager_name="Priya")
    v = employees.validate_new_employee(db, hr, draft)
    assert v.manager_name == "Priya Sharma" and v.email.startswith("raj.kumar@")
    e = employees.create_employee(db, hr, v)
    assert e.emp_code == "E010" and e.manager.full_name == "Priya Sharma"


def test_create_reports_missing_fields(db, hr):
    with pytest.raises(ValidationFailed, match="manager_name"):
        employees.validate_new_employee(db, hr, EmployeeDraft(full_name="Raj Kumar",
                                        designation="Java Developer", department="Engineering"))


def test_create_rejects_duplicate(db, hr):
    with pytest.raises(ValidationFailed, match="duplicate"):
        employees.validate_new_employee(db, hr, EmployeeDraft(
            full_name="arjun mehta", designation="Java Developer", department="Engineering", manager_name="Priya"))


def test_only_hr_can_create(db, priya):
    with pytest.raises(PermissionDenied):
        employees.validate_new_employee(db, priya, EmployeeDraft(
            full_name="X Y", designation="QA Engineer", department="QA", manager_name="Suresh"))


# --- recommendations ---
def test_recommendations_for_java_dev_exclude_existing(db, hr):
    arjun_emp = employees.get_employee(db, hr, "Arjun")
    rec = courses.recommend_for_employee(db, hr, arjun_emp)
    codes = {r["code"] for r in rec["recommended"]}
    assert {"SPR201", "SQL101", "SCD201", "PRIV101"} <= codes
    assert not codes & {"SEC101", "POSH101", "JAVA201", "GIT101"}  # already taken
    assert all(r["reason"] for r in rec["recommended"])


def test_recommendations_by_department_and_designation(db):
    codes = {r.course.code for r in courses.mandatory_courses_for(db, "QA Engineer", "QA")}
    assert codes == {"SEC101", "POSH101", "COC101", "PRIV101", "QA201", "QA202"}


# --- assignment ---
def test_manager_assigns_to_own_team(db, priya):
    emp = employees.get_employee(db, priya, "Arjun")
    plan = training.plan_assignment(db, priya, emp, ["Spring Boot", "SQL101", "JAVA201"])
    assert [c["code"] for c in plan["to_assign"]] == ["SPR201", "SQL101"]
    assert "already active" in plan["skipped"][0]["reason"]
    created = training.assign_courses(db, priya, emp, ["SPR201", "SQL101"])
    assert len(created) == 2
    # second time -> nothing new (duplicate prevention)
    assert training.assign_courses(db, priya, emp, ["SPR201"]) == []


def test_manager_cannot_assign_other_team(db, hr, priya):
    lakshmi = employees.get_employee(db, hr, "Lakshmi")
    with pytest.raises(PermissionDenied):
        training.plan_assignment(db, priya, lakshmi, ["SQL101"])


def test_employee_cannot_assign(db, arjun):
    emp = employees.get_employee(db, arjun, "Arjun")
    with pytest.raises(PermissionDenied):
        training.plan_assignment(db, arjun, emp, ["SQL101"])


# --- status, progress, approval ---
def test_training_status_buckets(db, arjun):
    st = training.training_status(db, arjun, employees.get_employee(db, arjun, "Arjun"))
    assert len(st["completed"]) == 2 and len(st["overdue"]) == 1
    assert len(st["pending_approval"]) == 1 and len(st["pending"]) == 1


def test_progress_submit_approve(db, arjun, priya):
    emp = employees.get_employee(db, arjun, "Arjun")
    coc = next(a for a in emp.assignments if a.course.code == "COC101")
    training.update_progress(db, arjun, coc.id, 80)
    training.submit_for_approval(db, arjun, coc.id)
    assert coc.status == AssignmentStatus.PENDING_APPROVAL
    assert len(training.pending_approvals(db, priya)) == 2
    training.decide_approval(db, priya, coc.id, approve=True)
    assert coc.status == AssignmentStatus.COMPLETED


def test_team_summary_and_metrics(db, priya, hr):
    team = training.team_summary(db, priya)
    assert {t["full_name"] for t in team} == {"Arjun Mehta", "Divya Menon", "Karthik Raman", "Meera Pillai"}
    m = training.dashboard_metrics(db, hr)
    assert m["Total Employees"] == 9 and m["Overdue Courses"] == 4


# --- update employee ---
def test_update_plan_shows_old_and_new_and_saves_nothing(db, hr):
    meera = employees.get_employee(db, hr, "Meera")
    plan = employees.plan_employee_update(db, hr, meera, {
        "designation": "Senior DevOps Engineer", "department": "Engineering",  # same dept -> dropped
        "manager_name": "Suresh", "email": ""})                              # empty -> ignored
    assert [(r["field"], r["old"], r["new"]) for r in plan] == [
        ("designation", "DevOps Engineer", "Senior DevOps Engineer"),
        ("manager", "Priya Sharma", "Suresh Nair")]
    assert meera.designation == "DevOps Engineer"  # plan only, not saved


def test_update_employee_saves(db, hr):
    meera = employees.get_employee(db, hr, "E009")
    employees.update_employee(db, hr, meera, {"designation": "Senior DevOps Engineer", "manager_name": "Suresh"})
    assert meera.designation == "Senior DevOps Engineer" and meera.manager.full_name == "Suresh Nair"


@pytest.mark.parametrize("changes,msg", [
    ({"designation": "DevOps Engineer"}, "Nothing to change"),
    ({"email": "not-an-email"}, "not a valid email"),
    ({"email": "arjun.mehta@example-techjays.test"}, "already used"),
    ({"manager_name": "Nobody Here"}, "not found"),
    ({"manager_name": "Meera"}, "own manager"),
    ({"full_name": "Hacker"}, "cannot be updated"),
])
def test_update_validation(db, hr, changes, msg):
    meera = employees.get_employee(db, hr, "Meera")
    with pytest.raises(ValidationFailed, match=msg):
        employees.plan_employee_update(db, hr, meera, changes)


def test_only_hr_can_update(db, priya, arjun):
    for actor in (priya, arjun):
        me = employees.get_employee(db, actor, "Arjun")
        with pytest.raises(PermissionDenied):
            employees.update_employee(db, actor, me, {"designation": "CTO"})
