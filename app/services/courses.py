"""Course catalogue and mandatory-course recommendations."""
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import AssignmentStatus, Course, Employee, MandatoryCourseRule
from app.security.auth import CurrentUser
from app.security.rbac import require_view
from app.services.errors import NotFound


def to_dict(c: Course) -> dict:
    return {"code": c.code, "title": c.title, "category": c.category,
            "duration_hours": c.duration_hours, "description": c.description}


def list_courses(s: Session, category: str | None = None) -> list[Course]:
    stmt = select(Course).where(Course.is_active)
    if category:
        stmt = stmt.where(func.lower(Course.category) == category.lower())
    return list(s.scalars(stmt.order_by(Course.category, Course.code)))


def find_course(s: Session, ident: str) -> Course:
    """Resolve by code ('SPR201') or title fragment ('Spring Boot')."""
    ident = ident.strip()
    c = s.scalar(select(Course).where(func.upper(Course.code) == ident.upper()))
    if c:
        return c
    matches = list(s.scalars(select(Course).where(Course.title.ilike(f"%{ident}%"))))
    if len(matches) == 1:
        return matches[0]
    if not matches:
        raise NotFound(f"No course found matching '{ident}'.")
    raise NotFound(f"'{ident}' matches several courses: "
                   + ", ".join(f"{m.code} ({m.title})" for m in matches))


@dataclass
class Recommendation:
    course: Course
    reason: str


def mandatory_courses_for(s: Session, designation: str, department: str) -> list[Recommendation]:
    desig, dept = designation.strip().lower(), department.strip().lower()
    out: dict[int, Recommendation] = {}
    for r in s.scalars(select(MandatoryCourseRule)):
        if r.department and r.department.lower() != dept:
            continue
        if r.designation and r.designation.lower() != desig:
            continue
        if r.course.is_active and r.course_id not in out:
            out[r.course_id] = Recommendation(r.course, r.reason)
    return sorted(out.values(), key=lambda x: x.course.code)


def recommend_for_employee(s: Session, actor: CurrentUser, emp: Employee) -> dict:
    """Mandatory courses for the employee's role, minus ones already active or
    completed. Returns recommendations plus what was skipped and why."""
    require_view(actor, emp)
    from app.services.training import current_assignments  # fresh from DB
    taken = {a.course_id: a.status for a in current_assignments(s, emp)
             if a.status != AssignmentStatus.CANCELLED}
    recs, skipped = [], []
    for rec in mandatory_courses_for(s, emp.designation, emp.department):
        if rec.course.id in taken:
            skipped.append({"code": rec.course.code, "title": rec.course.title,
                            "status": taken[rec.course.id].value})
        else:
            recs.append({"code": rec.course.code, "title": rec.course.title, "reason": rec.reason})
    return {"employee": emp.full_name, "designation": emp.designation,
            "department": emp.department, "recommended": recs, "already_assigned": skipped}
