from datetime import date, timedelta

import pytest
from sqlalchemy.exc import IntegrityError

from app.db.models import CourseAssignment, Employee, Role, User
from app.security.auth import authenticate


def test_seed_counts(db):
    assert db.query(Employee).count() == 9
    assert db.query(User).count() == 6


def test_passwords_are_hashed(db):
    u = db.query(User).filter_by(username="arjun").one()
    assert u.password_hash.startswith("$2") and "Demo@123" not in u.password_hash


def test_authenticate(db):
    cu = authenticate(db, "priya", "Demo@123")
    assert cu and cu.role == Role.MANAGER and cu.display_name == "Priya Sharma"
    assert authenticate(db, "priya", "wrong") is None
    assert authenticate(db, "nobody", "Demo@123") is None


def test_duplicate_active_assignment_blocked_by_db(db):
    arjun = db.query(Employee).filter_by(emp_code="E004").one()
    existing = next(a for a in arjun.assignments if a.course.code == "JAVA201")
    db.add(CourseAssignment(employee_id=arjun.id, course_id=existing.course_id,
                            due_date=date.today() + timedelta(days=5)))
    with pytest.raises(IntegrityError):
        db.flush()


def test_missing_data_folder_is_created(tmp_path):
    """A fresh clone has no data/ folder; the app must create it, not crash."""
    from app.db.session import init_db, make_engine
    db_file = tmp_path / "not" / "there" / "training.db"
    init_db(make_engine(f"sqlite:///{db_file.as_posix()}"))
    assert db_file.exists()
