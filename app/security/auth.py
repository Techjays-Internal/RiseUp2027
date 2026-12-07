"""Authentication + the CurrentUser identity object.

CurrentUser is created ONLY by `authenticate()` after a password check and is
bound into the agent's tools by the application. The LLM never supplies or
changes it, so it cannot escalate privileges."""
from dataclasses import dataclass

import bcrypt
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Role, User


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode(), password_hash.encode())
    except ValueError:
        return False


@dataclass(frozen=True)
class CurrentUser:
    user_id: int
    username: str
    role: Role
    employee_id: int | None
    display_name: str


def authenticate(session: Session, username: str, password: str) -> CurrentUser | None:
    user = session.scalar(select(User).where(User.username == username.strip().lower()))
    if not user or not user.is_active or not verify_password(password, user.password_hash):
        return None
    name = user.employee.full_name if user.employee else user.username
    return CurrentUser(user.id, user.username, user.role, user.employee_id, name)
