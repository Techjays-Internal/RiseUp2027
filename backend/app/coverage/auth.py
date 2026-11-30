"""Minimal demo RBAC — not a real identity provider.

Two roles for W1 (PRD.md §5a): `so` and `manager`. Identity comes from an
`X-User-Id` header the frontend sets after a demo "login" (role-select, no
password) — good enough for a bootcamp demo, not meant to be production auth.
"""

import sqlite3

from fastapi import Header, HTTPException

MANAGER_ID = "MGR-001"
MANAGER_NAME = "Territory Manager (demo)"


class CurrentUser:
    def __init__(self, user_id: str, role: str, name: str):
        self.user_id = user_id
        self.role = role
        self.name = name


def resolve_user(conn: sqlite3.Connection, user_id: str) -> CurrentUser:
    if user_id == MANAGER_ID:
        return CurrentUser(user_id=MANAGER_ID, role="manager", name=MANAGER_NAME)
    row = conn.execute(
        "SELECT so_id, name FROM sales_officers WHERE so_id = ?", (user_id,)
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=401, detail=f"unknown user {user_id!r}")
    return CurrentUser(user_id=row["so_id"], role="so", name=row["name"])


def get_current_user(x_user_id: str = Header(...)) -> CurrentUser:
    from .db import get_connection  # local import avoids a module-load cycle

    conn = get_connection()
    try:
        return resolve_user(conn, x_user_id)
    finally:
        conn.close()


def require_manager(user: CurrentUser) -> None:
    if user.role != "manager":
        raise HTTPException(status_code=403, detail="manager role required")


def require_self_or_manager(user: CurrentUser, so_id: str) -> None:
    if user.role == "manager":
        return
    if user.user_id != so_id:
        raise HTTPException(status_code=403, detail="can only view your own profile")
