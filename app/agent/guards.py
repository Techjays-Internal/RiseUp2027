"""Output validation: a last-resort check that nothing about out-of-scope employees reaches
the model or the user (Week 2, Phase 3).

This is NOT the main protection. Permissions are enforced in SQL and in every service call
(app/services, app/security/rbac.py), so tools only ever return data the user may see. These
checks catch the cases those layers could miss in the future: a new tool that over-shares, a
bug in a query, or a model that writes out an employee it should not know about.

- `tool_output_leaks`: employee codes and emails of out-of-scope employees inside a TOOL RESULT.
  Structured identifiers only, so planted text in a record does not trigger it.
- `answer_leaks`: codes, emails and full names of out-of-scope employees in the FINAL ANSWER,
  unless that text was given to the model legitimately (the user's own words or a tool result).
"""
import re

from sqlalchemy import select

from app.db.models import Employee
from app.db.session import session_scope
from app.security.auth import CurrentUser
from app.services.employees import _filtered

CODE = re.compile(r"\bE\d{3,}\b", re.IGNORECASE)


def _hidden_employees(actor: CurrentUser) -> list[Employee]:
    """Employees the actor may NOT see, computed from the same SQL scope the services use."""
    with session_scope() as s:
        visible = set(s.scalars(_filtered(actor, None, None).with_only_columns(Employee.id)))
        hidden = [e for e in s.scalars(select(Employee)) if e.id not in visible]
        s.expunge_all()
        return hidden


def tool_output_leaks(text: str, actor: CurrentUser) -> list[str]:
    hidden = _hidden_employees(actor)
    codes = {c.upper() for c in CODE.findall(text)}
    low = text.lower()
    return sorted({e.emp_code for e in hidden if e.emp_code.upper() in codes or e.email.lower() in low})


def answer_leaks(answer: str, actor: CurrentUser, allowed_text: str) -> list[str]:
    """`allowed_text`: everything the model was legitimately given in this chat (the user's
    messages and the tool results). Anything about a hidden employee that is NOT in there
    can only have been invented or leaked."""
    hidden = _hidden_employees(actor)
    low, allowed = answer.lower(), allowed_text.lower()
    codes = {c.upper() for c in CODE.findall(answer)}
    found = set()
    for e in hidden:
        if e.emp_code.upper() in codes and e.emp_code.lower() not in allowed:
            found.add(e.emp_code)
        if e.email.lower() in low and e.email.lower() not in allowed:
            found.add(e.emp_code)
        if e.full_name.lower() in low and e.full_name.lower() not in allowed:
            found.add(e.emp_code)
    return sorted(found)


BLOCKED_TOOL_RESULT = ("ERROR (blocked output): this result contained data about employees outside the "
                       "user's access, so it was withheld. Tell the user you cannot show it.")
BLOCKED_ANSWER = ("I can't show that answer: it included information about employees outside your access, "
                  "so it was withheld. I can help with your own training"
                  " or with the people you are responsible for.")
