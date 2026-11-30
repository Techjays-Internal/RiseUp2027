"""Assignments, training status, progress, approvals and dashboard metrics."""
from datetime import date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import (
    ACTIVE_STATUSES, Approval, AssignmentStatus as S, Course, CourseAssignment, Employee, Role,
)
from app.security.auth import CurrentUser
from app.security.rbac import require, require_assign, require_role, require_view
from app.services.courses import find_course
from app.services.errors import NotFound, ServiceError, ValidationFailed


def assignment_dict(a: CourseAssignment) -> dict:
    return {"id": a.id, "employee": a.employee.full_name, "code": a.course.code,
            "title": a.course.title, "status": "OVERDUE" if a.is_overdue else a.status.value,
            "progress_pct": a.progress_pct, "due_date": a.due_date.isoformat(),
            "mandatory": a.is_mandatory}


# ---------- assignment ----------

def current_assignments(s: Session, emp: Employee) -> list[CourseAssignment]:
    """Fresh list of an employee's assignments straight from the database."""
    s.flush()
    return list(s.scalars(select(CourseAssignment).where(CourseAssignment.employee_id == emp.id)))

def plan_assignment(s: Session, actor: CurrentUser, emp: Employee, course_idents: list[str]) -> dict:
    """Validate a proposed assignment WITHOUT writing. Splits courses into
    `to_assign` and `skipped` (with reasons)."""
    require_assign(actor, emp)
    if not course_idents:
        raise ValidationFailed("No courses were specified.")
    from app.services.courses import mandatory_courses_for
    mandatory_ids = {r.course.id for r in mandatory_courses_for(s, emp.designation, emp.department)}
    # Read fresh from the DB (not the cached emp.assignments list) so that
    # assignments made earlier in this session are seen -> no duplicates.
    status_by_course = {a.course_id: a.status for a in current_assignments(s, emp)}
    to_assign, skipped, seen = [], [], set()
    for ident in course_idents:
        try:
            c = find_course(s, ident)
        except NotFound as e:
            skipped.append({"course": ident, "reason": str(e)})
            continue
        if c.id in seen:
            continue
        seen.add(c.id)
        st = status_by_course.get(c.id)
        if st in ACTIVE_STATUSES:
            skipped.append({"course": f"{c.code} {c.title}", "reason": f"already active ({st.value})"})
        elif st == S.COMPLETED:
            skipped.append({"course": f"{c.code} {c.title}", "reason": "already completed"})
        else:
            to_assign.append({"code": c.code, "title": c.title,
                              "mandatory": c.id in mandatory_ids,
                              "due_date": (date.today() + timedelta(days=c.default_due_days)).isoformat()})
    return {"employee": emp.full_name, "emp_code": emp.emp_code,
            "to_assign": to_assign, "skipped": skipped}


def assign_courses(s: Session, actor: CurrentUser, emp: Employee, course_codes: list[str]) -> list[CourseAssignment]:
    """Write assignments. Re-validates everything (plan may be stale)."""
    plan = plan_assignment(s, actor, emp, course_codes)
    created = []
    for item in plan["to_assign"]:
        c = s.scalar(select(Course).where(Course.code == item["code"]))
        a = CourseAssignment(employee_id=emp.id, course_id=c.id, assigned_by_user_id=actor.user_id,
                             is_mandatory=item["mandatory"], status=S.ASSIGNED,
                             due_date=date.fromisoformat(item["due_date"]))
        s.add(a)
        created.append(a)
    s.flush()
    for a in created:
        s.refresh(a)
    return created


# ---------- status ----------

def training_status(s: Session, actor: CurrentUser, emp: Employee) -> dict:
    require_view(actor, emp)
    rows = [assignment_dict(a) for a in current_assignments(s, emp) if a.status != S.CANCELLED]
    buckets = {"completed": [], "overdue": [], "pending_approval": [], "pending": []}
    for r in rows:
        if r["status"] == "COMPLETED":
            buckets["completed"].append(r)
        elif r["status"] == "OVERDUE":
            buckets["overdue"].append(r)
        elif r["status"] == "PENDING_APPROVAL":
            buckets["pending_approval"].append(r)
        else:
            buckets["pending"].append(r)
    total = len(rows)
    return {
        "employee": emp.full_name, "emp_code": emp.emp_code, "designation": emp.designation,
        "total": total, "completion_rate_pct": round(100 * len(buckets["completed"]) / total) if total else 0,
        **{k: [{x: r[x] for x in ("id", "code", "title", "status", "progress_pct", "due_date", "mandatory")} for r in v]
           for k, v in buckets.items()},
    }


def team_members(s: Session, actor: CurrentUser, manager: Employee | None = None) -> list[Employee]:
    """Manager: own direct reports. HR: reports of the given manager."""
    if actor.role == Role.MANAGER:
        mgr_id = actor.employee_id
    else:
        require_role(actor, Role.HR_ADMIN)
        if manager is None:
            raise ValidationFailed("Please specify which manager's team to show.")
        mgr_id = manager.id
    return list(s.scalars(select(Employee).where(Employee.manager_id == mgr_id, Employee.is_active)
                          .order_by(Employee.full_name)))


def team_summary(s: Session, actor: CurrentUser, manager: Employee | None = None) -> list[dict]:
    out = []
    for e in team_members(s, actor, manager):
        st = training_status(s, actor, e)
        out.append({"emp_code": e.emp_code, "full_name": e.full_name, "designation": e.designation,
                    "total": st["total"], "completed": len(st["completed"]),
                    "pending": len(st["pending"]), "overdue": len(st["overdue"]),
                    "pending_approval": len(st["pending_approval"])})
    return out


# ---------- employee progress & approvals ----------

def _own_assignment(s: Session, actor: CurrentUser, assignment_id: int) -> CourseAssignment:
    a = s.get(CourseAssignment, assignment_id)
    if not a:
        raise NotFound("Assignment not found.")
    require(a.employee_id == actor.employee_id, "You can only update your own training.")
    return a


def update_progress(s: Session, actor: CurrentUser, assignment_id: int, pct: int) -> CourseAssignment:
    a = _own_assignment(s, actor, assignment_id)
    if a.status not in (S.ASSIGNED, S.IN_PROGRESS):
        raise ServiceError(f"Cannot update progress while status is {a.status.value}.")
    if not 0 <= pct <= 100:
        raise ValidationFailed("Progress must be between 0 and 100.")
    a.progress_pct = pct
    a.status = S.IN_PROGRESS if pct > 0 else S.ASSIGNED
    s.flush()
    return a


def submit_for_approval(s: Session, actor: CurrentUser, assignment_id: int) -> CourseAssignment:
    a = _own_assignment(s, actor, assignment_id)
    if a.status not in (S.ASSIGNED, S.IN_PROGRESS):
        raise ServiceError(f"Cannot submit while status is {a.status.value}.")
    a.progress_pct, a.status = 100, S.PENDING_APPROVAL
    s.add(Approval(assignment_id=a.id, submitted_by_user_id=actor.user_id))
    s.flush()
    return a


def pending_approvals(s: Session, actor: CurrentUser) -> list[CourseAssignment]:
    stmt = select(CourseAssignment).join(Employee).where(CourseAssignment.status == S.PENDING_APPROVAL)
    if actor.role == Role.MANAGER:
        stmt = stmt.where(Employee.manager_id == actor.employee_id)
    elif actor.role != Role.HR_ADMIN:
        return []
    return list(s.scalars(stmt))


def decide_approval(s: Session, actor: CurrentUser, assignment_id: int, approve: bool, comment: str = "") -> CourseAssignment:
    a = s.get(CourseAssignment, assignment_id)
    if not a:
        raise NotFound("Assignment not found.")
    require_assign(actor, a.employee)
    if a.status != S.PENDING_APPROVAL:
        raise ServiceError("This assignment is not awaiting approval.")
    approval = next((x for x in reversed(a.approvals) if x.decision is None), None)
    if approval:
        approval.decision = "APPROVED" if approve else "REJECTED"
        approval.decided_by_user_id, approval.decided_at, approval.comment = actor.user_id, datetime.now(), comment
    if approve:
        a.status, a.completed_at = S.COMPLETED, datetime.now()
    else:
        a.status = S.IN_PROGRESS
    s.flush()
    return a


# ---------- dashboard ----------

def dashboard_metrics(s: Session, actor: CurrentUser) -> dict:
    stmt = select(CourseAssignment).join(Employee)
    if actor.role == Role.MANAGER:
        stmt = stmt.where(Employee.manager_id == actor.employee_id)
        emp_count = s.query(Employee).filter(Employee.manager_id == actor.employee_id).count()
    elif actor.role == Role.EMPLOYEE:
        stmt = stmt.where(Employee.id == actor.employee_id)
        emp_count = 1
    else:
        emp_count = s.query(Employee).filter(Employee.is_active).count()
    rows = list(s.scalars(stmt))
    return {
        "Total Employees": emp_count,
        "Available Courses": s.query(Course).filter(Course.is_active).count(),
        "Active Assignments": sum(a.status in ACTIVE_STATUSES for a in rows),
        "Completed Courses": sum(a.status == S.COMPLETED for a in rows),
        "Pending Approvals": sum(a.status == S.PENDING_APPROVAL for a in rows),
        "Overdue Courses": sum(a.is_overdue for a in rows),
    }
