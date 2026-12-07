"""Entry point.  Run from the project folder:   streamlit run app/ui/main.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # make `app` importable

import streamlit as st  # noqa: E402

from app.db.models import Role  # noqa: E402
from app.db.seed import DEMO_PASSWORD, EMPLOYEES, ensure_seeded  # noqa: E402
from app.db.session import session_scope  # noqa: E402
from app.security.auth import authenticate  # noqa: E402
from app.ui.common import ROLE_BADGE, ROLE_CAN, ROLE_LABEL  # noqa: E402

st.set_page_config(page_title="TechJays Training Agent", page_icon=":material/school:", layout="wide")


@st.cache_resource
def _init_db():
    ensure_seeded()
    return True


_init_db()


# Synthetic demo accounts: (username, full name, role, designation), taken from the seed data.
DEMO_ACCOUNTS = [(username, name, role, desig)
                 for _code, name, desig, _dept, _mgr, username, role in EMPLOYEES if username]


def fill_demo_login(username: str) -> None:
    """Button callback: runs before the form is drawn, so it can set the form's fields.
    The password goes only into the masked field; it is never written on the page."""
    st.session_state.login_username = username
    st.session_state.login_password = DEMO_PASSWORD


# Welcome banner in the Techjays colours (black -> royal blue -> teal). Static HTML, no user input.
HERO = """
<div style="background:linear-gradient(120deg,#0A0A0A 0%,#1D4ED8 58%,#0D9488 100%);
            border-radius:18px;padding:34px 38px;color:#FFFFFF;">
  <div style="display:inline-block;background:rgba(255,255,255,.16);padding:5px 14px;border-radius:999px;
              font-size:.78rem;font-weight:600;letter-spacing:.06em;">TECHJAYS · RISE UP 2027 · AI AGENT</div>
  <div style="font-size:2.3rem;font-weight:700;line-height:1.18;margin:16px 0 10px;">
    Training, managed by an AI&nbsp;agent<br>you can trust</div>
  <div style="font-size:1.06rem;opacity:.92;max-width:600px;line-height:1.55;">
    One place for HR, managers and employees to assign courses, track progress and approve
    completions, just by asking in plain English.</div>
</div>
"""

FEATURES = [
    (":material/smart_toy:", "Ask in plain English",
     "Type “Assign SQL training to Arjun” or “Which of my courses are overdue?” and the assistant does the work."),
    (":material/verified_user:", "You stay in control",
     "The agent never changes anything on its own. Every add, edit or assignment waits for your Confirm."),
    (":material/lock:", "Right data for the right person",
     "HR sees everyone, managers see their team, employees see only their own training."),
    (":material/insights:", "Progress at a glance",
     "Dashboards show completion rates, overdue courses and approvals that are waiting."),
]

STEPS = [("1", "Ask", "Tell the assistant what you need, in your own words."),
         ("2", "The agent prepares it", "It looks up the right people and courses and checks your permissions."),
         ("3", "You confirm", "Review the summary card and click Confirm. Only then is it saved.")]


def login_page():
    left, _, right = st.columns([1.35, 0.08, 1])
    with left:
        st.html(HERO)
        st.space("small")
        for row in (FEATURES[:2], FEATURES[2:]):
            with st.container(horizontal=True):
                for icon, title, text in row:
                    with st.container(border=True, height="stretch"):
                        st.markdown(f"#### {icon} {title}")
                        st.caption(text)
        st.subheader("How it works", icon=":material/route:")
        with st.container(horizontal=True):
            for num, title, text in STEPS:
                with st.container(border=True, height="stretch"):
                    st.markdown(f":blue-badge[Step {num}] **{title}**")
                    st.caption(text)

    with right:
        with st.container(border=True):
            st.subheader("Welcome back", icon=":material/school:")
            st.caption("Log in to the TechJays Training Agent.")
            with st.form("login", border=False):
                username = st.text_input("Username", key="login_username")
                password = st.text_input("Password", type="password", key="login_password")
                if st.form_submit_button("Log in", type="primary", width="stretch", icon=":material/login:"):
                    with session_scope() as s:
                        user = authenticate(s, username, password)
                    if user:
                        st.session_state.user = user
                        st.rerun()
                    else:
                        st.error("Invalid username or password.")
        with st.container(border=True):
            st.markdown("**New here? Try a demo account**")
            st.caption("Pick a role to see what it can do. Clicking a person fills in the login for you.")
            for role in (Role.HR_ADMIN, Role.MANAGER, Role.EMPLOYEE):
                with st.container(border=True):
                    st.badge(ROLE_LABEL[role], icon=ROLE_BADGE[role][1], color=ROLE_BADGE[role][0])
                    st.caption(ROLE_CAN[role])
                    with st.container(horizontal=True):
                        for uname, name, r, desig in DEMO_ACCOUNTS:
                            if r == role:
                                st.button(name, key=f"demo_{uname}", icon=":material/person:",
                                          help=f"{desig} · username `{uname}`",
                                          on_click=fill_demo_login, args=(uname,))
        st.caption(":material/info: All names and records are synthetic demo data.")


def logout():
    st.session_state.clear()
    st.rerun()


user = st.session_state.get("user")
if user is None:
    st.navigation([st.Page(login_page, title="Log in", icon=":material/login:")], position="hidden").run()
    st.stop()

V = "views/"
pages = [
    st.Page(V + "dashboard.py", title="Dashboard", icon=":material/dashboard:", default=True),
    st.Page(V + "chat.py", title="AI assistant", icon=":material/smart_toy:"),
]
if user.role == Role.HR_ADMIN:
    pages += [st.Page(V + "employees.py", title="Employees", icon=":material/badge:"),
              st.Page(V + "assign.py", title="Assign courses", icon=":material/assignment_add:")]
if user.role == Role.MANAGER:
    pages += [st.Page(V + "team.py", title="My team", icon=":material/groups:"),
              st.Page(V + "assign.py", title="Assign courses", icon=":material/assignment_add:")]
if user.role in (Role.MANAGER, Role.EMPLOYEE):
    pages += [st.Page(V + "my_training.py", title="My training", icon=":material/school:")]
pages += [st.Page(V + "courses.py", title="Course catalogue", icon=":material/menu_book:")]

with st.sidebar:
    st.markdown("### :material/school: Training Agent")
    with st.container(border=True):
        st.markdown(f"**{user.display_name}**")
        st.badge(ROLE_LABEL[user.role], icon=ROLE_BADGE[user.role][1], color=ROLE_BADGE[user.role][0])
        st.caption(f"Signed in as `{user.username}`")
        if st.button("Log out", width="stretch", icon=":material/logout:"):
            logout()

st.navigation(pages).run()
