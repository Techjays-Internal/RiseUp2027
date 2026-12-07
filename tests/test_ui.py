"""Headless UI smoke tests: every page renders for every role without errors."""
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from app.db import session as dbs  # noqa: E402

from app.db.seed import ensure_seeded  # noqa: E402
from app.security.auth import authenticate  # noqa: E402

ensure_seeded()

ROOT = Path(__file__).resolve().parent.parent
V = str(ROOT / "app/ui/views") + "/"
ROLE_PAGES = {
    "hr.admin": ["dashboard", "employees", "assign", "courses", "chat"],
    "priya": ["dashboard", "team", "assign", "my_training", "courses"],
    "arjun": ["dashboard", "my_training", "courses"],
}


def _user(username):
    with dbs.session_scope() as s:
        return authenticate(s, username, "Demo@123")


@pytest.mark.parametrize("username,page", [(u, p) for u, ps in ROLE_PAGES.items() for p in ps])
def test_page_renders(username, page):
    at = AppTest.from_file(V + page + ".py", default_timeout=30)
    at.session_state["user"] = _user(username)
    at.run()
    assert not at.exception, at.exception
    assert not at.error, [e.value for e in at.error]


def test_login_flow():
    at = AppTest.from_file(str(ROOT / "app/ui/main.py"), default_timeout=30).run()
    at.text_input[0].input("priya")
    at.text_input[1].input("wrong")
    at.button[0].click().run()
    assert at.error and "Invalid" in at.error[0].value
    at.text_input[1].input("Demo@123")
    at.button[0].click().run()
    assert not at.exception
    assert at.session_state["user"].display_name == "Priya Sharma"


def test_manager_assign_page_only_lists_own_team():
    at = AppTest.from_file(V + "assign.py", default_timeout=30)
    at.session_state["user"] = _user("priya")
    at.run()
    options = at.selectbox[0].options
    assert any("Arjun" in o for o in options)
    assert not any("Lakshmi" in o for o in options)


def test_employee_submits_course(app_db):
    at = AppTest.from_file(V + "my_training.py", default_timeout=30)
    at.session_state["user"] = _user("lakshmi")
    at.run()
    submit = next(b for b in at.button if b.label.startswith("Submit"))
    submit.click().run()
    assert not at.exception
    assert "submitted for manager approval" in at.success[0].value
    # The real check: was it SAVED in the database? (this caught a real bug)
    assert _status("E007", "QA201") == "PENDING_APPROVAL"


def _status(emp_code, course_code):
    from sqlalchemy import select
    from app.db.models import Course, CourseAssignment, Employee
    with dbs.session_scope() as s:
        return s.scalar(select(CourseAssignment.status).join(Employee).join(Course)
                        .where(Employee.emp_code == emp_code, Course.code == course_code)).value


def test_employee_overdue_course_submit_is_saved_and_not_overdue(app_db):
    """Arjun's JAVA201 is overdue; after submitting it must be saved and show as awaiting approval."""
    at = AppTest.from_file(V + "my_training.py", default_timeout=30)
    at.session_state["user"] = _user("arjun")
    at.run()
    assert "Overdue (1)" in at.tabs[0].label
    next(b for b in at.button if b.label.startswith("Submit")).click().run()  # first submit = overdue tab
    assert _status("E004", "JAVA201") == "PENDING_APPROVAL"
    assert "Overdue (0)" in at.tabs[0].label and "Awaiting approval (2)" in at.tabs[2].label


def test_progress_save_is_saved(app_db):
    at = AppTest.from_file(V + "my_training.py", default_timeout=30)
    at.session_state["user"] = _user("arjun")
    at.run()
    at.slider[0].set_value(50)
    next(b for b in at.button if b.label == "Save").click().run()
    from sqlalchemy import select
    from app.db.models import Course, CourseAssignment, Employee
    with dbs.session_scope() as s:
        pct = s.scalar(select(CourseAssignment.progress_pct).join(Employee).join(Course)
                       .where(Employee.emp_code == "E004", Course.code == "JAVA201"))
    assert pct == 50


def test_manager_approve_is_saved(app_db):
    at = AppTest.from_file(V + "team.py", default_timeout=30)
    at.session_state["user"] = _user("priya")
    at.run()
    next(b for b in at.button if b.label == "Approve").click().run()
    assert not at.exception
    assert _status("E004", "GIT101") == "COMPLETED"


def test_assign_page_confirm_is_saved(app_db):
    at = AppTest.from_file(V + "assign.py", default_timeout=30)
    at.session_state["user"] = _user("priya")
    at.run()
    at.selectbox[0].select_index([i for i, o in enumerate(at.selectbox[0].options) if "Meera" in o][0]).run()
    next(b for b in at.button if "Confirm" in b.label).click().run()
    assert not at.exception
    assert _status("E009", "K8S301") == "ASSIGNED"


def test_chat_confirm_flow(app_db):
    """Chat page: user asks -> confirmation card with checkboxes -> Confirm -> saved."""
    from app.agent.graph import build_agent
    from tests.test_agent import ScriptedLLM

    priya = _user("priya")
    at = AppTest.from_file(V + "chat.py", default_timeout=30)
    at.session_state["user"] = priya
    at.session_state["agent"] = build_agent(priya, llm=ScriptedLLM(script=[
        ("assign_courses", {"employee": "Arjun", "course_names_or_codes": ["Spring Boot", "SQL"]}),
        "Done! Assigned SPR201 to Arjun.",
    ]))
    at.session_state["agent_user"] = priya.user_id
    at.session_state["thread_id"] = "t1"
    at.run()
    at.chat_input[0].set_value("Assign Spring Boot and SQL to Arjun").run()
    assert not at.exception
    assert len(at.checkbox) == 2 and at.chat_input[0].disabled  # waiting for confirmation
    at.checkbox[1].uncheck()                                       # untick SQL101
    next(b for b in at.button if "Confirm" in b.label).click().run()
    assert not at.exception
    assert any("Done! Assigned" in m.value for m in at.markdown)

    with dbs.session_scope() as s:
        from sqlalchemy import select
        from app.db.models import CourseAssignment, Employee
        arjun = s.scalar(select(Employee).where(Employee.emp_code == "E004"))
        codes = {a.course.code for a in s.scalars(select(CourseAssignment).where(CourseAssignment.employee_id == arjun.id))}
        assert "SPR201" in codes and "SQL101" not in codes


def test_hr_edit_employee_is_saved(app_db):
    at = AppTest.from_file(V + "employees.py", default_timeout=30)
    at.session_state["user"] = _user("hr.admin")
    at.run()
    pick = next(sb for sb in at.selectbox if sb.label == "Select employee")
    pick.select_index([i for i, o in enumerate(pick.options) if "Meera" in o][0]).run()
    next(t for t in at.text_input if t.label == "Designation").input("Senior DevOps Engineer")
    next(b for b in at.button if b.label == "Review changes").click().run()
    assert not at.exception
    with dbs.session_scope() as s:  # reviewed, not yet saved
        from sqlalchemy import select
        from app.db.models import Employee
        assert s.scalar(select(Employee.designation).where(Employee.emp_code == "E009")) == "DevOps Engineer"
    next(b for b in at.button if "Confirm" in b.label).click().run()
    assert not at.exception
    assert "Saved changes for Meera Pillai" in at.success[0].value
    with dbs.session_scope() as s:
        assert s.scalar(select(Employee.designation).where(Employee.emp_code == "E009")) == "Senior DevOps Engineer"


def test_manager_sees_no_edit_form():
    at = AppTest.from_file(V + "employees.py", default_timeout=30)
    at.session_state["user"] = _user("priya")
    at.run()
    assert not any(b.label == "Review changes" for b in at.button)


def test_chat_without_api_key_shows_friendly_message(monkeypatch):
    from app.config import get_settings
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    get_settings.cache_clear()
    try:
        at = AppTest.from_file(V + "chat.py", default_timeout=30)
        at.session_state["user"] = _user("priya")
        at.run()
        assert not at.exception
        assert "not set up" in at.error[0].value
    finally:
        monkeypatch.undo()
        get_settings.cache_clear()


# ---------- Welcome page, demo logins, quick actions and theme (UI update, 10 Dec 2026) ----------
MAIN = str(ROOT / "app/ui/main.py")


def _visible_text(at):
    """Everything a user can read on the page (text, captions, badges, buttons, html)."""
    parts = [e.value for kind in ("title", "subheader", "markdown", "caption", "error", "success", "info")
             for e in getattr(at, kind)]
    parts += [b.label for b in at.button] + [str(h.proto) for h in at.get("html")]
    parts += [str(b.proto) for b in at.get("badge")]
    return "\n".join(map(str, parts))


def test_demo_account_button_fills_login_and_never_shows_the_password():
    from app.db.seed import DEMO_PASSWORD
    at = AppTest.from_file(MAIN, default_timeout=30).run()
    assert DEMO_PASSWORD not in _visible_text(at)                  # not written anywhere on the page
    at.button(key="demo_priya").click().run()
    assert at.text_input(key="login_username").value == "priya"
    pw = at.text_input(key="login_password")
    assert pw.value == DEMO_PASSWORD and pw.proto.type == pw.proto.PASSWORD  # filled, but masked
    assert DEMO_PASSWORD not in _visible_text(at)
    assert "user" not in at.session_state                           # filling is not logging in
    next(b for b in at.button if b.label == "Log in").click().run()
    assert not at.exception
    assert at.session_state["user"].display_name == "Priya Sharma"


def test_every_seeded_login_has_a_demo_button_and_nothing_else():
    from app.db.seed import EMPLOYEES
    at = AppTest.from_file(MAIN, default_timeout=30).run()
    usernames = {u for *_, u, _r in EMPLOYEES if u}
    buttons = {b.key.removeprefix("demo_") for b in at.button if (b.key or "").startswith("demo_")}
    assert buttons == usernames == {"hr.admin", "priya", "suresh", "arjun", "divya", "lakshmi"}
    assert not any(t.placeholder for t in at.text_input)            # no hard-coded hint like "e.g. priya"
    for uname in usernames:                                         # every button logs in as that user
        at = AppTest.from_file(MAIN, default_timeout=30).run()
        at.button(key=f"demo_{uname}").click().run()
        next(b for b in at.button if b.label == "Log in").click().run()
        assert at.session_state["user"].username == uname


def test_welcome_page_tells_a_new_user_what_the_app_does():
    from app.db.models import Role
    from app.ui.common import ROLE_CAN
    at = AppTest.from_file(MAIN, default_timeout=30).run()
    text = _visible_text(at)
    assert "Training, managed by an AI" in text                     # the banner
    for heading in ("Ask in plain English", "You stay in control", "Right data for the right person",
                    "Progress at a glance", "How it works", "You confirm"):
        assert heading in text, heading
    for role in Role:                                               # each demo role says what it can do
        assert ROLE_CAN[role] in text
    assert at.button[0].label == "Log in"                           # the form is still the first button


@pytest.mark.parametrize("username,expected", [
    ("hr.admin", ["Ask the AI assistant", "Manage employees", "Assign courses", "Browse courses"]),
    ("priya", ["Ask the AI assistant", "My team", "Assign courses", "Browse courses"]),
    ("arjun", ["Ask the AI assistant", "My training", "Browse courses"]),
])
def test_dashboard_welcome_card_and_quick_actions_per_role(username, expected):
    from app.ui.common import ROLE_CAN
    at = AppTest.from_file(MAIN, default_timeout=30)
    at.session_state["user"] = _user(username)
    at.run()
    assert not at.exception, at.exception
    labels = [b.label for b in at.button if b.label != "Log out"]
    assert labels == expected                                       # no button to a page the role can't open
    assert any(ROLE_CAN[at.session_state["user"].role] in m.value for m in at.markdown)
    next(b for b in at.button if b.label == "Ask the AI assistant").click().run()
    assert not at.exception, at.exception
    assert any(t.value == "AI training assistant" for t in at.title)  # switched to the chat page


def test_theme_uses_the_techjays_brand_colours_in_light_and_dark():
    import tomllib
    cfg = tomllib.loads((ROOT / ".streamlit/config.toml").read_text(encoding="utf-8"))["theme"]
    light, dark = cfg["light"], cfg["dark"]
    assert light["primaryColor"] == "#1D4ED8" and light["backgroundColor"] == "#FFFFFF"  # royal blue, white
    assert light["textColor"] == "#0A0A0A" and light["sidebar"]["backgroundColor"] == "#0A0A0A"  # black
    assert light["greenColor"] == "#0D9488" and light["sidebar"]["primaryColor"] == "#14B8A6"  # teal green
    assert dark["backgroundColor"] == "#0A0A0A" and "sidebar" in dark  # both modes defined: toggle stays
