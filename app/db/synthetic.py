"""Synthetic employees for scale tests (bootcamp rule: synthetic data only).

`add_synthetic_employees(s, total=150)` tops the demo data up to `total` employees:
"Test Person 010" ... "Test Person 150", alternating between Priya's Engineering team
and Suresh's QA team. Used by tests, eval cases and demo scripts, always on a temporary
database: it is never run against data/training.db.
"""
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import Employee


def add_synthetic_employees(s: Session, total: int = 150) -> int:
    """Returns how many employees were added."""
    have = s.scalar(select(func.count()).select_from(Employee)) or 0
    priya = s.scalar(select(Employee).where(Employee.emp_code == "E002"))
    suresh = s.scalar(select(Employee).where(Employee.emp_code == "E003"))
    added = 0
    for i in range(have + 1, total + 1):
        eng = i % 2 == 0
        s.add(Employee(emp_code=f"E{i:03d}", full_name=f"Test Person {i:03d}",
                       designation="Java Developer" if eng else "QA Engineer",
                       department="Engineering" if eng else "QA",
                       email=f"test.person.{i:03d}@example-techjays.test",
                       manager_id=(priya if eng else suresh).id))
        added += 1
    s.flush()
    return added
