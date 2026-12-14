"""SQLAlchemy ORM models. Portable across SQLite and PostgreSQL."""
from __future__ import annotations

import enum
from datetime import date, datetime

from sqlalchemy import (
    Boolean, Date, DateTime, Enum, ForeignKey, Index, Integer, String, Text,
    UniqueConstraint, func, text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class Role(str, enum.Enum):
    HR_ADMIN = "HR_ADMIN"
    MANAGER = "MANAGER"
    EMPLOYEE = "EMPLOYEE"


class AssignmentStatus(str, enum.Enum):
    ASSIGNED = "ASSIGNED"
    IN_PROGRESS = "IN_PROGRESS"
    PENDING_APPROVAL = "PENDING_APPROVAL"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"


ACTIVE_STATUSES = (
    AssignmentStatus.ASSIGNED,
    AssignmentStatus.IN_PROGRESS,
    AssignmentStatus.PENDING_APPROVAL,
)


class Employee(Base):
    __tablename__ = "employees"

    id: Mapped[int] = mapped_column(primary_key=True)
    emp_code: Mapped[str] = mapped_column(String(20), unique=True)
    full_name: Mapped[str] = mapped_column(String(120), index=True)
    email: Mapped[str] = mapped_column(String(200), unique=True)
    designation: Mapped[str] = mapped_column(String(100))
    department: Mapped[str] = mapped_column(String(100))
    manager_id: Mapped[int | None] = mapped_column(ForeignKey("employees.id"))
    date_of_joining: Mapped[date] = mapped_column(Date, default=date.today)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    manager: Mapped[Employee | None] = relationship(remote_side=[id], back_populates="reports")
    reports: Mapped[list[Employee]] = relationship(back_populates="manager")
    assignments: Mapped[list[CourseAssignment]] = relationship(back_populates="employee")


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(60), unique=True)
    password_hash: Mapped[str] = mapped_column(String(200))
    role: Mapped[Role] = mapped_column(Enum(Role, native_enum=False, length=20))
    employee_id: Mapped[int | None] = mapped_column(ForeignKey("employees.id"), unique=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    employee: Mapped[Employee | None] = relationship()


class Course(Base):
    __tablename__ = "courses"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(20), unique=True)
    title: Mapped[str] = mapped_column(String(150))
    description: Mapped[str] = mapped_column(Text, default="")
    category: Mapped[str] = mapped_column(String(60))
    duration_hours: Mapped[int] = mapped_column(Integer, default=1)
    default_due_days: Mapped[int] = mapped_column(Integer, default=30)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class MandatoryCourseRule(Base):
    """A course is mandatory for employees matching department and/or designation.
    NULL in a column means 'any'. Both NULL = mandatory for everyone."""
    __tablename__ = "mandatory_course_rules"
    __table_args__ = (UniqueConstraint("course_id", "department", "designation"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id"))
    department: Mapped[str | None] = mapped_column(String(100))
    designation: Mapped[str | None] = mapped_column(String(100))
    reason: Mapped[str] = mapped_column(String(250), default="")

    course: Mapped[Course] = relationship()


class CourseAssignment(Base):
    __tablename__ = "course_assignments"
    __table_args__ = (
        # At most one *active* assignment per employee+course (partial unique index).
        Index(
            "uq_active_assignment", "employee_id", "course_id", unique=True,
            sqlite_where=text("status IN ('ASSIGNED','IN_PROGRESS','PENDING_APPROVAL')"),
            postgresql_where=text("status IN ('ASSIGNED','IN_PROGRESS','PENDING_APPROVAL')"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("employees.id"), index=True)
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id"))
    assigned_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    is_mandatory: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[AssignmentStatus] = mapped_column(
        Enum(AssignmentStatus, native_enum=False, length=20), default=AssignmentStatus.ASSIGNED
    )
    progress_pct: Mapped[int] = mapped_column(Integer, default=0)
    assigned_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    due_date: Mapped[date] = mapped_column(Date)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime)

    employee: Mapped[Employee] = relationship(back_populates="assignments")
    course: Mapped[Course] = relationship()
    approvals: Mapped[list[Approval]] = relationship(back_populates="assignment")

    @property
    def is_overdue(self) -> bool:
        # Once submitted (PENDING_APPROVAL) the employee has done their part,
        # so it is "awaiting approval", not overdue.
        return (self.status in (AssignmentStatus.ASSIGNED, AssignmentStatus.IN_PROGRESS)
                and self.due_date < date.today())


class Approval(Base):
    __tablename__ = "approvals"

    id: Mapped[int] = mapped_column(primary_key=True)
    assignment_id: Mapped[int] = mapped_column(ForeignKey("course_assignments.id"))
    submitted_by_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    submitted_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    decided_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime)
    decision: Mapped[str | None] = mapped_column(String(20))  # APPROVED / REJECTED
    comment: Mapped[str] = mapped_column(String(500), default="")

    assignment: Mapped[CourseAssignment] = relationship(back_populates="approvals")


class ChatThread(Base):
    """One row per chat conversation. The messages themselves live in the LangGraph
    checkpointer (data/checkpoints.db); this table only remembers which conversation
    is each user's current one, so a chat survives an app restart."""
    __tablename__ = "chat_threads"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    thread_id: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
