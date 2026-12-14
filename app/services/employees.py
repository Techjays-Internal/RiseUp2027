"""Employee management: scoped search, lookup, validation and creation."""
import re
from datetime import date
from difflib import get_close_matches

from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.db.models import Employee, Role
from app.security.auth import CurrentUser
from app.security.rbac import require_role, require_view
from app.services.errors import Ambiguous, NotFound, ValidationFailed

REQUIRED_FIELDS = ("full_name", "designation", "department", "manager_name")


class EmployeeDraft(BaseModel):
    """Input for creating an employee. Fields may be missing while the agent is
    still collecting them from the user."""
    full_name: str | None = None
    designation: str | None = None
    department: str | None = None
    manager_name: str | None = None
    email: str | None = None
    date_of_joining: date | None = None

    @field_validator("full_name", "designation", "department", "manager_name", "email")
    @classmethod
    def _strip(cls, v):
        v = v.strip() if isinstance(v, str) else v
        return v or None

    def missing_fields(self) -> list[str]:
        return [f for f in REQUIRED_FIELDS if not getattr(self, f)]


class ValidatedEmployee(BaseModel):
    full_name: str
    designation: str
    department: str
    manager_id: int
    manager_name: str
    email: str
    date_of_joining: date = Field(default_factory=date.today)


def to_dict(e: Employee) -> dict:
    return {
        "emp_code": e.emp_code, "full_name": e.full_name, "email": e.email,
        "designation": e.designation, "department": e.department,
        "manager": e.manager.full_name if e.manager else None,
        "date_of_joining": e.date_of_joining.isoformat(),
    }


def _scope(stmt, actor: CurrentUser):
    """Restrict an Employee query to what the actor may see."""
    if actor.role == Role.HR_ADMIN:
        return stmt
    if actor.role == Role.MANAGER:
        return stmt.where(or_(Employee.manager_id == actor.employee_id,
                              Employee.id == actor.employee_id))
    return stmt.where(Employee.id == actor.employee_id)


def search_employees(s: Session, actor: CurrentUser, query: str | None = None,
                     department: str | None = None) -> list[Employee]:
    # emp_code is unique, so the order is total: pages never overlap or skip anyone.
    return list(s.scalars(_filtered(actor, query, department)
                          .order_by(Employee.full_name, Employee.emp_code)))


def _filtered(actor: CurrentUser, query: str | None, department: str | None):
    """The scoped, filtered employee query (no order/limit). RBAC is applied FIRST, in SQL."""
    stmt = _scope(select(Employee).where(Employee.is_active), actor)
    if query:
        q = f"%{query.strip()}%"
        stmt = stmt.where(or_(Employee.full_name.ilike(q), Employee.emp_code.ilike(q),
                              Employee.designation.ilike(q)))
    if department:
        stmt = stmt.where(func.lower(Employee.department) == department.strip().lower())
    return stmt


def _count_by_department(s: Session, stmt) -> dict[str, int]:
    sub = stmt.order_by(None).subquery()
    rows = s.execute(select(sub.c.department, func.count()).group_by(sub.c.department).order_by(sub.c.department))
    return {d: n for d, n in rows}


def search_employees_page(s: Session, actor: CurrentUser, query: str | None = None,
                          department: str | None = None, page: int = 1, page_size: int = 25) -> dict:
    """One page of the employees the actor may see, with the true total. `total` is counted
    in SQL over the same scoped query, so it is exact, and `complete` says whether this page
    holds everyone (never report a partial page as the full list)."""
    page_size = max(1, min(int(page_size), 200))
    stmt = _filtered(actor, query, department)
    total = s.scalar(select(func.count()).select_from(stmt.order_by(None).subquery())) or 0
    pages = max(1, -(-total // page_size))
    page = max(1, min(int(page), pages))
    rows = list(s.scalars(stmt.order_by(Employee.full_name, Employee.emp_code)
                          .offset((page - 1) * page_size).limit(page_size)))
    first = (page - 1) * page_size + 1 if rows else 0
    # Counts over the WHOLE matching set (not just this page), so a summary needs no extra pages.
    by_dept = _count_by_department(s, stmt)
    return {"total": total, "by_department": by_dept, "page": page, "pages": pages, "page_size": page_size,
            "showing": f"{first}-{first + len(rows) - 1} of {total}" if rows else f"0 of {total}",
            "has_more": page < pages, "complete": pages == 1, "employees": rows}


def _match_by_name(s: Session, identifier: str) -> list[Employee]:
    ident = identifier.strip()
    if re.fullmatch(r"[Ee]\d+", ident):
        return list(s.scalars(select(Employee).where(func.upper(Employee.emp_code) == ident.upper())))
    exact = list(s.scalars(select(Employee).where(func.lower(Employee.full_name) == ident.lower())))
    if exact:
        return exact
    return list(s.scalars(select(Employee).where(Employee.full_name.ilike(f"%{ident}%"))))


def get_employee(s: Session, actor: CurrentUser, identifier: str) -> Employee:
    """Resolve an employee by code or (partial) name, then enforce RBAC.
    Matching runs over all employees so that an out-of-scope request gets an
    explicit 'not authorized' instead of a misleading 'not found'."""
    matches = _match_by_name(s, identifier)
    if not matches:
        _raise_if_job_title(s, actor, identifier)
        raise NotFound(f"No employee found matching '{identifier}'. " + _suggest(s, actor, identifier))
    if len(matches) > 1:
        visible = [m for m in matches if _can_view(actor, m)]
        if len(visible) == 1:
            return visible[0]
        names = ", ".join(f"{m.full_name} ({m.emp_code})" for m in (visible or matches))
        raise Ambiguous(f"'{identifier}' matches several employees: {names}. Please be more specific.")
    require_view(actor, matches[0])
    return matches[0]


def _raise_if_job_title(s: Session, actor: CurrentUser, identifier: str) -> None:
    """'the QA Engineer' is a job title, not a person. List the people (that the actor may see)
    who have it, so the model asks which one instead of guessing or giving up."""
    title = re.sub(r"^(the|a|an|our|my)\s+", "", identifier.strip(), flags=re.IGNORECASE)
    title = re.sub(r"'s$", "", title).strip()  # "the QA Engineer's" -> "QA Engineer" (never strips a plain s)
    people = list(s.scalars(_filtered(actor, None, None).where(func.lower(Employee.designation) == title.lower())
                            .order_by(Employee.full_name)))
    if people:
        names = ", ".join(f"{e.full_name} ({e.emp_code})" for e in people)
        raise Ambiguous(f"'{identifier}' is a job title, not a name. {len(people)} employee(s) you can see have "
                        f"it: {names}. Ask the user which person they mean; do not pick one yourself.")


def suggest_employees(s: Session, actor: CurrentUser, identifier: str, n: int = 3) -> list[Employee]:
    """Close spellings ('Arjn' -> Arjun Mehta), only among employees the actor may see,
    so a suggestion never reveals someone outside their scope."""
    visible = [e for e in s.scalars(select(Employee)) if _can_view(actor, e)]
    keys: dict[str, Employee] = {}
    for e in visible:
        for k in (e.full_name, *e.full_name.split()):
            keys.setdefault(k.lower(), e)
    found = []
    for k in get_close_matches(identifier.strip().lower(), keys, n=n * 2, cutoff=0.6):
        if keys[k] not in found:
            found.append(keys[k])
    return found[:n]


def _suggest(s: Session, actor: CurrentUser, identifier: str) -> str:
    near = suggest_employees(s, actor, identifier)
    if not near:
        return "No similar names either. Tell the user this person was not found; do not guess."
    names = ", ".join(f"{e.full_name} ({e.emp_code})" for e in near)
    return f"Did you mean: {names}? If one clearly matches, call the tool again with that code."


def _can_view(actor, emp) -> bool:
    from app.security.rbac import can_view_employee
    return can_view_employee(actor, emp)


def _make_email(s: Session, full_name: str) -> str:
    base = re.sub(r"[^a-z.]", "", full_name.lower().replace(" ", "."))
    email, n = f"{base}@example-techjays.test", 1
    while s.scalar(select(Employee).where(Employee.email == email)):
        n += 1
        email = f"{base}{n}@example-techjays.test"
    return email


def validate_new_employee(s: Session, actor: CurrentUser, draft: EmployeeDraft) -> ValidatedEmployee:
    require_role(actor, Role.HR_ADMIN)
    missing = draft.missing_fields()
    if missing:
        raise ValidationFailed("Missing required information: " + ", ".join(missing))

    dup = s.scalar(select(Employee).where(func.lower(Employee.full_name) == draft.full_name.lower()))
    if dup:
        raise ValidationFailed(
            f"Possible duplicate: an employee named {dup.full_name} already exists "
            f"({dup.emp_code}, {dup.designation}). Not creating a second record.")
    if draft.email and s.scalar(select(Employee).where(func.lower(Employee.email) == draft.email.lower())):
        raise ValidationFailed(f"Email {draft.email} is already in use.")

    managers = _match_by_name(s, draft.manager_name)
    if not managers:
        raise ValidationFailed(f"Manager '{draft.manager_name}' was not found.")
    if len(managers) > 1:
        names = ", ".join(f"{m.full_name} ({m.emp_code})" for m in managers)
        raise ValidationFailed(f"Manager name is ambiguous: {names}.")
    mgr = managers[0]

    return ValidatedEmployee(
        full_name=draft.full_name.title() if draft.full_name.islower() else draft.full_name,
        designation=draft.designation, department=draft.department,
        manager_id=mgr.id, manager_name=mgr.full_name,
        email=draft.email or _make_email(s, draft.full_name),
        date_of_joining=draft.date_of_joining or date.today(),
    )


def _next_emp_code(s: Session) -> str:
    codes = s.scalars(select(Employee.emp_code)).all()
    nums = [int(c[1:]) for c in codes if c[1:].isdigit()]
    return f"E{(max(nums) + 1) if nums else 1:03d}"


def create_employee(s: Session, actor: CurrentUser, data: ValidatedEmployee) -> Employee:
    require_role(actor, Role.HR_ADMIN)
    emp = Employee(emp_code=_next_emp_code(s), full_name=data.full_name, email=data.email,
                   designation=data.designation, department=data.department,
                   manager_id=data.manager_id, date_of_joining=data.date_of_joining)
    s.add(emp)
    s.flush()
    return emp


UPDATABLE = ("designation", "department", "manager_name", "email")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def plan_employee_update(s: Session, actor: CurrentUser, emp: Employee, changes: dict) -> list[dict]:
    """Validate proposed changes WITHOUT writing. Returns one row per real change:
    {"field", "old", "new"} (+ "manager_id" for a manager change). Empty values are
    ignored ("not changing this"); values equal to the current one are dropped."""
    require_role(actor, Role.HR_ADMIN)
    bad = set(changes) - set(UPDATABLE)
    if bad:
        raise ValidationFailed(f"These fields cannot be updated: {', '.join(sorted(bad))}. "
                               f"Updatable fields: {', '.join(UPDATABLE)}.")
    plan = []
    for field in UPDATABLE:
        new = (changes.get(field) or "").strip()
        if not new:
            continue
        if field == "manager_name":
            mgrs = _match_by_name(s, new)
            if not mgrs:
                raise ValidationFailed(f"Manager '{new}' was not found.")
            if len(mgrs) > 1:
                names = ", ".join(f"{m.full_name} ({m.emp_code})" for m in mgrs)
                raise ValidationFailed(f"Manager name is ambiguous: {names}.")
            mgr = mgrs[0]
            if mgr.id == emp.id:
                raise ValidationFailed("An employee cannot be their own manager.")
            if mgr.id != emp.manager_id:
                plan.append({"field": "manager", "old": emp.manager.full_name if emp.manager else None,
                             "new": mgr.full_name, "manager_id": mgr.id})
            continue
        if field == "email":
            if not EMAIL_RE.match(new):
                raise ValidationFailed(f"'{new}' is not a valid email address.")
            other = s.scalar(select(Employee).where(func.lower(Employee.email) == new.lower(),
                                                    Employee.id != emp.id))
            if other:
                raise ValidationFailed(f"Email {new} is already used by {other.full_name} ({other.emp_code}).")
        old = getattr(emp, field)
        if new != old:
            plan.append({"field": field, "old": old, "new": new})
    if not plan:
        raise ValidationFailed("Nothing to change: the new values are empty or the same as the current ones.")
    return plan


def update_employee(s: Session, actor: CurrentUser, emp: Employee, changes: dict) -> list[dict]:
    """Apply changes (re-validated, since a confirmed plan may be stale). Returns the applied plan."""
    plan = plan_employee_update(s, actor, emp, changes)
    for row in plan:
        if row["field"] == "manager":
            emp.manager_id = row["manager_id"]
        else:
            setattr(emp, row["field"], row["new"])
    s.flush()
    s.refresh(emp)
    return plan


def visible_departments(s: Session, actor: CurrentUser) -> list[str]:
    """Departments of the employees the actor may see (a manager's filter never lists
    departments of other teams)."""
    stmt = _filtered(actor, None, None).with_only_columns(Employee.department).distinct()
    return sorted(set(s.scalars(stmt)))


def list_departments(s: Session) -> list[str]:
    return sorted(set(s.scalars(select(Employee.department))))


def list_designations(s: Session) -> list[str]:
    return sorted(set(s.scalars(select(Employee.designation))))
