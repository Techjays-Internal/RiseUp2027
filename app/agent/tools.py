"""The tools the AI may ask us to run.

Each tool is a thin wrapper around a tested service function. The logged-in
user (`actor`) is bound here by our code, so the LLM can never choose or
change who it is acting as. Write tools pause with `interrupt()` and only save
after the user confirms in the UI.
"""
import json
from functools import wraps

from langchain_core.tools import tool
from langgraph.types import interrupt

from app.db.session import session_scope
from app.security.auth import CurrentUser
from app.security.rbac import PermissionDenied
from app.services import courses, employees, training
from app.services.employees import EmployeeDraft
from app.services.errors import ServiceError


def _out(data) -> str:
    return json.dumps(data, default=str, ensure_ascii=False)


def _safe(fn):
    """Turn business/permission errors into a message the LLM can explain."""
    @wraps(fn)
    def wrapper(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except PermissionDenied as e:
            return f"ERROR (not authorized): {e}"
        except ServiceError as e:
            return f"ERROR: {e}"
    return wrapper


def make_tools(actor: CurrentUser) -> list:

    @tool
    @_safe
    def search_employees(query: str = "", department: str = "") -> str:
        """Search employees by name, employee code or designation, optionally filtered by
        department. Leave both empty to list everyone the user is allowed to see."""
        with session_scope() as s:
            rows = employees.search_employees(s, actor, query or None, department or None)
            return _out({"count": len(rows), "employees": [employees.to_dict(e) for e in rows]})

    @tool
    @_safe
    def get_employee_details(employee: str) -> str:
        """Get one employee's profile and a summary of their training. `employee` is a
        name (full or partial) or an employee code like E004."""
        with session_scope() as s:
            e = employees.get_employee(s, actor, employee)
            st = training.training_status(s, actor, e)
            return _out({"profile": employees.to_dict(e),
                         "training_summary": {k: len(st[k]) for k in
                                              ("completed", "pending", "overdue", "pending_approval")}})

    @tool
    @_safe
    def create_employee(full_name: str = "", designation: str = "", department: str = "",
                        manager_name: str = "", email: str = "") -> str:
        """Create a new employee record (HR/Admin only). Requires full name, designation
        (e.g. Java Developer), department (e.g. Engineering) and manager name. Email is
        optional and generated if omitted. The user is asked to confirm before saving."""
        draft = EmployeeDraft(full_name=full_name, designation=designation, department=department,
                              manager_name=manager_name, email=email or None)
        with session_scope() as s:
            data = employees.validate_new_employee(s, actor, draft)

        decision = interrupt({"action": "create_employee", "title": "Create this employee?",
                              "details": data.model_dump(mode="json", exclude={"manager_id"})})
        if not decision.get("approved"):
            return "CANCELLED: the user did not confirm. No employee was created."

        with session_scope() as s:
            data = employees.validate_new_employee(s, actor, draft)  # re-check, state may have changed
            e = employees.create_employee(s, actor, data)
            return _out({"status": "CREATED", "employee": employees.to_dict(e)})

    @tool
    @_safe
    def update_employee(employee: str, designation: str = "", department: str = "",
                        manager_name: str = "", email: str = "") -> str:
        """Update an existing employee's designation, department, manager or email
        (HR/Admin only). `employee` is a name or code like E004. Pass only the fields
        that should change; leave the others empty. The user confirms before saving."""
        changes = {"designation": designation, "department": department,
                   "manager_name": manager_name, "email": email}
        with session_scope() as s:
            e = employees.get_employee(s, actor, employee)
            code, name = e.emp_code, e.full_name
            plan = employees.plan_employee_update(s, actor, e, changes)

        decision = interrupt({"action": "update_employee",
                              "title": f"Update {name} ({code})?",
                              "emp_code": code,
                              "changes": [{k: r[k] for k in ("field", "old", "new")} for r in plan]})
        if not decision.get("approved"):
            return "CANCELLED: the user did not confirm. No changes were saved."

        with session_scope() as s:
            e = employees.get_employee(s, actor, code)  # by code: the name may be ambiguous later
            applied = employees.update_employee(s, actor, e, changes)
            return _out({"status": "UPDATED", "employee": employees.to_dict(e),
                         "changes": [{k: r[k] for k in ("field", "old", "new")} for r in applied]})

    @tool
    @_safe
    def list_courses(category: str = "") -> str:
        """List the training course catalogue, optionally filtered by category
        (Compliance, Engineering, Technical, Quality, DevOps, Leadership, Elective)."""
        with session_scope() as s:
            return _out([courses.to_dict(c) for c in courses.list_courses(s, category or None)])

    @tool
    @_safe
    def recommend_courses(employee: str) -> str:
        """Recommend the mandatory courses for an employee based on their designation and
        department, excluding courses already assigned or completed, with the reason for each."""
        with session_scope() as s:
            e = employees.get_employee(s, actor, employee)
            return _out(courses.recommend_for_employee(s, actor, e))

    @tool
    @_safe
    def assign_courses(employee: str, course_names_or_codes: list[str]) -> str:
        """Assign one or more training courses to an employee. Courses can be codes
        (SQL101) or titles (Spring Boot). Duplicates and already-completed courses are
        skipped automatically. The user selects and confirms the courses before saving."""
        with session_scope() as s:
            e = employees.get_employee(s, actor, employee)
            plan = training.plan_assignment(s, actor, e, course_names_or_codes)
        if not plan["to_assign"]:
            return _out({"status": "NOTHING_TO_ASSIGN", "skipped": plan["skipped"]})

        decision = interrupt({"action": "assign_courses", "title": f"Assign courses to {plan['employee']}?",
                              "employee": plan["employee"], "emp_code": plan["emp_code"],
                              "options": plan["to_assign"], "skipped": plan["skipped"]})
        if not decision.get("approved"):
            return "CANCELLED: the user did not confirm. No courses were assigned."
        offered = {c["code"] for c in plan["to_assign"]}
        selected = [c for c in decision.get("selected", []) if c in offered]  # only what we offered
        if not selected:
            return "CANCELLED: the user deselected all courses. Nothing was assigned."

        with session_scope() as s:
            e = employees.get_employee(s, actor, employee)
            created = training.assign_courses(s, actor, e, selected)
            return _out({"status": "ASSIGNED", "employee": e.full_name,
                         "assigned": [{"code": a.course.code, "title": a.course.title,
                                       "due_date": a.due_date} for a in created],
                         "not_selected": sorted(offered - set(selected)), "skipped": plan["skipped"]})

    @tool
    @_safe
    def get_my_team() -> str:
        """List the logged-in manager's direct reports with their training counts
        (total, completed, pending, overdue, awaiting approval). Managers only."""
        with session_scope() as s:
            return _out(training.team_summary(s, actor))

    @tool
    @_safe
    def get_training_status(employee: str = "") -> str:
        """Get an employee's courses grouped as completed, pending, overdue and pending
        approval. Leave `employee` empty for the logged-in user's own training."""
        with session_scope() as s:
            if employee:
                e = employees.get_employee(s, actor, employee)
            else:
                if actor.employee_id is None:
                    return "ERROR: the logged-in user has no employee profile."
                from app.db.models import Employee
                e = s.get(Employee, actor.employee_id)
            return _out(training.training_status(s, actor, e))

    return [search_employees, get_employee_details, create_employee, update_employee, list_courses,
            recommend_courses, assign_courses, get_my_team, get_training_status]
