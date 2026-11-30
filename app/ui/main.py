"""Entry point.  Run from the project folder:   streamlit run app/ui/main.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # make `app` importable

import streamlit as st  # noqa: E402

from app.db.models import Role  # noqa: E402
from app.db.seed import DEMO_PASSWORD, ensure_seeded  # noqa: E402
from app.db.session import session_scope  # noqa: E402
from app.security.auth import authenticate  # noqa: E402
from app.ui.common import ROLE_LABEL  # noqa: E402

st.set_page_config(page_title="TechJays Training Agent", page_icon="🎓", layout="wide")


@st.cache_resource
def _init_db():
    ensure_seeded()
    return True


_init_db()


def login_page():
    st.title("🎓 TechJays Training Agent")
    st.caption("AI-powered training & workforce development · Rise Up 2027")
    col, _ = st.columns([1, 1])
    with col:
        with st.form("login"):
            username = st.text_input("Username")
            password = st.text_input("Password", type="password")
            if st.form_submit_button("Log in", type="primary", use_container_width=True):
                with session_scope() as s:
                    user = authenticate(s, username, password)
                if user:
                    st.session_state.user = user
                    st.rerun()
                else:
                    st.error("Invalid username or password.")
        with st.expander("Demo accounts (synthetic data)"):
            st.markdown(
                f"Password for all: `{DEMO_PASSWORD}`\n\n"
                "| Username | Role |\n|---|---|\n"
                "| `hr.admin` | HR / Admin |\n| `priya` | Manager (Engineering) |\n"
                "| `suresh` | Manager (QA) |\n| `arjun` | Employee (Java Developer) |\n"
                "| `lakshmi` | Employee (QA Engineer) |")


def logout():
    st.session_state.clear()
    st.rerun()


user = st.session_state.get("user")
if user is None:
    st.navigation([st.Page(login_page, title="Login", icon="🔑")]).run()
    st.stop()

V = "views/"
pages = [
    st.Page(V + "dashboard.py", title="Dashboard", icon="📊", default=True),
    st.Page(V + "chat.py", title="AI Assistant", icon="🤖"),
]
if user.role == Role.HR_ADMIN:
    pages += [st.Page(V + "employees.py", title="Employees", icon="👥"),
              st.Page(V + "assign.py", title="Assign Courses", icon="📝")]
if user.role == Role.MANAGER:
    pages += [st.Page(V + "team.py", title="My Team", icon="🧑‍🤝‍🧑"),
              st.Page(V + "assign.py", title="Assign Courses", icon="📝")]
if user.role in (Role.MANAGER, Role.EMPLOYEE):
    pages += [st.Page(V + "my_training.py", title="My Training", icon="🎓")]
pages += [st.Page(V + "courses.py", title="Course Catalogue", icon="📚")]

with st.sidebar:
    st.markdown(f"### 👤 {user.display_name}")
    st.caption(f"{ROLE_LABEL[user.role]} · `{user.username}`")
    if st.button("Log out", use_container_width=True):
        logout()

st.navigation(pages).run()
