"""Role-based access control. Deterministic code - the LLM is never consulted."""
from app.db.models import Employee, Role
from app.security.auth import CurrentUser


class PermissionDenied(Exception):
    pass


def is_direct_report(actor: CurrentUser, emp: Employee) -> bool:
    return actor.employee_id is not None and emp.manager_id == actor.employee_id


def can_view_employee(actor: CurrentUser, emp: Employee) -> bool:
    if actor.role == Role.HR_ADMIN:
        return True
    if emp.id == actor.employee_id:
        return True
    return actor.role == Role.MANAGER and is_direct_report(actor, emp)


def can_assign_courses(actor: CurrentUser, emp: Employee) -> bool:
    if actor.role == Role.HR_ADMIN:
        return True
    return actor.role == Role.MANAGER and is_direct_report(actor, emp)


def require(condition: bool, message: str) -> None:
    if not condition:
        raise PermissionDenied(message)


def require_view(actor: CurrentUser, emp: Employee) -> None:
    require(can_view_employee(actor, emp),
            "You are not authorized to access this employee's information.")


def require_assign(actor: CurrentUser, emp: Employee) -> None:
    require(can_assign_courses(actor, emp),
            "You are not authorized to assign courses to this employee.")


def require_role(actor: CurrentUser, *roles: Role) -> None:
    require(actor.role in roles, "Your role is not permitted to perform this operation.")
