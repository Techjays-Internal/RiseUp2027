"""Synthetic demo data. All names are fictional - no real TechJays employee data.

Run:  python -m app.db.seed --reset
"""
import argparse
from datetime import date, datetime, timedelta

from sqlalchemy.orm import Session

from app.db.models import (
    Approval, AssignmentStatus as S, Base, Course, CourseAssignment, Employee,
    MandatoryCourseRule, Role, User,
)
from app.security.auth import hash_password

DEMO_PASSWORD = "Demo@123"

COURSES = [
    # code, title, category, hours, due_days, description
    ("SEC101", "Information Security Awareness", "Compliance", 2, 14, "Phishing, passwords, device and data handling basics."),
    ("POSH101", "Prevention of Sexual Harassment (POSH)", "Compliance", 1, 14, "Workplace conduct and the POSH policy."),
    ("COC101", "Code of Conduct & Ethics", "Compliance", 1, 14, "Company values, ethics and conflict-of-interest rules."),
    ("PRIV101", "Data Privacy Fundamentals", "Compliance", 2, 30, "Handling personal data, GDPR/DPDP principles."),
    ("GIT101", "Git & Code Review Practices", "Engineering", 3, 30, "Branching, pull requests and review etiquette."),
    ("SCD201", "Secure Coding Practices", "Engineering", 4, 45, "OWASP Top 10 and secure-by-default coding."),
    ("JAVA201", "Core Java Fundamentals", "Technical", 8, 45, "Collections, streams, concurrency basics."),
    ("SPR201", "Spring Boot Essentials", "Technical", 10, 60, "REST services, JPA and testing with Spring Boot."),
    ("SQL101", "SQL Fundamentals", "Technical", 6, 45, "Joins, aggregation, indexing and query tuning."),
    ("PY201", "Python for Backend Development", "Technical", 8, 45, "Idiomatic Python, packaging and testing."),
    ("API201", "Building APIs with FastAPI", "Technical", 6, 60, "FastAPI, Pydantic validation and OpenAPI."),
    ("REACT201", "React Fundamentals", "Technical", 8, 45, "Components, hooks and state management."),
    ("QA201", "Test Automation with Selenium", "Quality", 8, 45, "UI test automation framework design."),
    ("QA202", "API Testing with Postman", "Quality", 4, 30, "Collections, assertions and CI runs."),
    ("DOCK201", "Docker & Containers", "DevOps", 6, 45, "Images, compose and container security."),
    ("K8S301", "Kubernetes Basics", "DevOps", 10, 60, "Pods, deployments, services and Helm."),
    ("LEAD301", "Leading Engineering Teams", "Leadership", 6, 60, "Feedback, delegation and 1:1s."),
    ("AWS101", "Cloud Fundamentals (AWS)", "Elective", 6, 60, "Core AWS services overview."),
    ("AI101", "Generative AI for Engineers", "Elective", 4, 45, "LLMs, prompting, RAG and agents."),
]

# course_code, department, designation, reason   (None = any)
RULES = [
    ("SEC101", None, None, "Mandatory for all employees (security policy)."),
    ("POSH101", None, None, "Mandatory for all employees (statutory requirement)."),
    ("COC101", None, None, "Mandatory for all employees."),
    ("PRIV101", None, None, "Mandatory for all employees handling any personal data."),
    ("GIT101", "Engineering", None, "All Engineering staff work in shared repositories."),
    ("SCD201", "Engineering", None, "All Engineering staff ship production code."),
    ("JAVA201", None, "Java Developer", "Core skill for the Java Developer role."),
    ("SPR201", None, "Java Developer", "Primary framework used by Java teams."),
    ("SQL101", None, "Java Developer", "Java services are backed by relational databases."),
    ("SQL101", None, "Python Developer", "Python services are backed by relational databases."),
    ("PY201", None, "Python Developer", "Core skill for the Python Developer role."),
    ("API201", None, "Python Developer", "Standard API framework for Python services."),
    ("REACT201", None, "Frontend Developer", "Standard frontend framework."),
    ("QA201", "QA", None, "All QA staff contribute to UI automation."),
    ("QA202", None, "QA Engineer", "API testing is part of every QA Engineer's work."),
    ("DOCK201", None, "DevOps Engineer", "Containers are the deployment unit."),
    ("K8S301", None, "DevOps Engineer", "Production runs on Kubernetes."),
    ("LEAD301", None, "Engineering Manager", "Required for people managers."),
    ("LEAD301", None, "QA Manager", "Required for people managers."),
]

# emp_code, name, designation, department, manager_code, username, role
EMPLOYEES = [
    ("E001", "Anitha Krishnan", "HR Manager", "HR", None, "hr.admin", Role.HR_ADMIN),
    ("E002", "Priya Sharma", "Engineering Manager", "Engineering", None, "priya", Role.MANAGER),
    ("E003", "Suresh Nair", "QA Manager", "QA", None, "suresh", Role.MANAGER),
    ("E004", "Arjun Mehta", "Java Developer", "Engineering", "E002", "arjun", Role.EMPLOYEE),
    ("E005", "Divya Menon", "Python Developer", "Engineering", "E002", "divya", Role.EMPLOYEE),
    ("E006", "Karthik Raman", "Frontend Developer", "Engineering", "E002", None, None),
    ("E007", "Lakshmi Iyer", "QA Engineer", "QA", "E003", "lakshmi", Role.EMPLOYEE),
    ("E008", "Naveen Kumar", "QA Engineer", "QA", "E003", None, None),
    ("E009", "Meera Pillai", "DevOps Engineer", "Engineering", "E002", None, None),
]

# emp_code, course_code, status, progress, due_offset_days (negative = past)
ASSIGNMENTS = [
    ("E004", "SEC101", S.COMPLETED, 100, -20),
    ("E004", "POSH101", S.COMPLETED, 100, -20),
    ("E004", "COC101", S.IN_PROGRESS, 40, 5),
    ("E004", "JAVA201", S.ASSIGNED, 0, -3),         # overdue
    ("E004", "GIT101", S.PENDING_APPROVAL, 100, 10),
    ("E005", "SEC101", S.COMPLETED, 100, -10),
    ("E005", "PY201", S.IN_PROGRESS, 60, 12),
    ("E005", "SQL101", S.ASSIGNED, 0, -1),          # overdue
    ("E006", "SEC101", S.IN_PROGRESS, 50, 7),
    ("E007", "SEC101", S.COMPLETED, 100, -15),
    ("E007", "QA201", S.IN_PROGRESS, 30, -2),       # overdue
    ("E007", "QA202", S.ASSIGNED, 0, 20),
    ("E008", "SEC101", S.ASSIGNED, 0, -5),          # overdue
    ("E009", "DOCK201", S.IN_PROGRESS, 70, 9),
    ("E002", "LEAD301", S.COMPLETED, 100, -30),
]


def seed(session: Session) -> None:
    courses = {}
    for code, title, cat, hours, due, desc in COURSES:
        c = Course(code=code, title=title, category=cat, duration_hours=hours,
                   default_due_days=due, description=desc)
        session.add(c)
        courses[code] = c
    session.flush()
    for code, dept, desig, reason in RULES:
        session.add(MandatoryCourseRule(course_id=courses[code].id, department=dept,
                                        designation=desig, reason=reason))

    emps, users = {}, {}
    pw = hash_password(DEMO_PASSWORD)
    for code, name, desig, dept, mgr, username, role in EMPLOYEES:
        e = Employee(emp_code=code, full_name=name, designation=desig, department=dept,
                     email=f"{name.lower().replace(' ', '.')}@example-techjays.test",
                     manager_id=emps[mgr].id if mgr else None,
                     date_of_joining=date(2024, 1, 15))
        session.add(e)
        session.flush()
        emps[code] = e
        if username:
            u = User(username=username, password_hash=pw, role=role, employee_id=e.id)
            session.add(u)
            users[code] = u
    session.flush()

    hr_user = users["E001"]
    today = date.today()
    for emp, course, status, prog, offset in ASSIGNMENTS:
        a = CourseAssignment(
            employee_id=emps[emp].id, course_id=courses[course].id,
            assigned_by_user_id=hr_user.id, is_mandatory=True, status=status,
            progress_pct=prog, due_date=today + timedelta(days=offset),
            completed_at=datetime.now() if status == S.COMPLETED else None,
        )
        session.add(a)
        session.flush()
        if status == S.PENDING_APPROVAL and emp in users:
            session.add(Approval(assignment_id=a.id, submitted_by_user_id=users[emp].id))


def ensure_seeded() -> None:
    """Create tables and demo data on first run (used by the UI)."""
    from app.db.session import get_engine, session_scope
    Base.metadata.create_all(get_engine())
    with session_scope() as s:
        if not s.query(Employee).count():
            seed(s)


def main() -> None:
    from app.db.session import get_engine, session_scope

    parser = argparse.ArgumentParser()
    parser.add_argument("--reset", action="store_true", help="drop and recreate all tables")
    args = parser.parse_args()
    engine = get_engine()
    if args.reset:
        Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with session_scope() as s:
        if s.query(Employee).count() and not args.reset:
            print("Database already seeded. Use --reset to recreate.")
            return
        seed(s)
    print(f"Seeded demo data. Demo password for all users: {DEMO_PASSWORD}")


if __name__ == "__main__":
    main()
