"""Small helpers shared by all UI pages."""
from contextlib import contextmanager

import pandas as pd
import streamlit as st

from app.db.models import Role
from app.db.session import get_sessionmaker
from app.security.auth import CurrentUser
from app.security.rbac import PermissionDenied
from app.services.errors import ServiceError

ROLE_LABEL = {Role.HR_ADMIN: "HR / Admin", Role.MANAGER: "Manager", Role.EMPLOYEE: "Employee"}

# (badge colour, Material icon) per role, used on the login page and in the sidebar.
ROLE_BADGE = {Role.HR_ADMIN: ("blue", ":material/admin_panel_settings:"),
              Role.MANAGER: ("green", ":material/supervisor_account:"),
              Role.EMPLOYEE: ("gray", ":material/person:")}

# What each role can do, in one line (login page and dashboard welcome).
ROLE_CAN = {Role.HR_ADMIN: "Add and edit employees, assign courses to anyone and see organisation-wide progress.",
            Role.MANAGER: "Track your team's training, assign courses to your team and approve completed courses.",
            Role.EMPLOYEE: "See your courses and due dates, update your progress and submit courses for approval."}

# Plain-text status for tables (dataframes can't show coloured badges, so a coloured dot is used).
STATUS_ICON = {"COMPLETED": "🟢 Completed", "OVERDUE": "🔴 Overdue", "PENDING_APPROVAL": "🟠 Awaiting approval",
               "IN_PROGRESS": "🔵 In progress", "ASSIGNED": "⚪ Assigned"}

# Markdown badges for status in cards and text.
STATUS_BADGE = {"COMPLETED": ":green-badge[:material/check_circle: Completed]",
                "OVERDUE": ":red-badge[:material/error: Overdue]",
                "PENDING_APPROVAL": ":orange-badge[:material/hourglass_top: Awaiting approval]",
                "IN_PROGRESS": ":blue-badge[:material/autorenew: In progress]",
                "ASSIGNED": ":gray-badge[:material/radio_button_unchecked: Assigned]"}

# Number columns shown as progress bars in every table.
PROGRESS_COLUMNS = ("Progress %", "Completion %")


def current_user() -> CurrentUser:
    user = st.session_state.get("user")
    if user is None:
        st.stop()
    return user


try:  # st.rerun() / st.stop() work by raising this (a BaseException, not an error)
    from streamlit.runtime.scriptrunner_utils.exceptions import ScriptControlException
except ImportError:  # pragma: no cover - older/newer Streamlit layouts
    from streamlit.runtime.scriptrunner import RerunException as ScriptControlException


@contextmanager
def db():
    """DB session for one page. Commits on success AND when the page calls
    st.rerun()/st.stop() (normal control flow); rolls back on errors and shows
    a friendly message instead of crashing."""
    s = get_sessionmaker()()
    try:
        yield s
        s.commit()
    except ScriptControlException:
        s.commit()
        raise
    except PermissionDenied as e:
        s.rollback()
        st.error(str(e), icon=":material/lock:")
    except ServiceError as e:
        s.rollback()
        st.warning(str(e))
    except Exception:
        s.rollback()
        raise
    finally:
        s.close()


def table(rows: list[dict], columns: dict[str, str] | None = None) -> None:
    if not rows:
        st.caption("Nothing to show yet.")
        return
    df = pd.DataFrame(rows)
    if "status" in df:
        df["status"] = df["status"].map(lambda s: STATUS_ICON.get(s, s))
    if columns:
        df = df[[c for c in columns if c in df]].rename(columns=columns)
    config = {c: st.column_config.ProgressColumn(c, min_value=0, max_value=100, format="%d%%")
              for c in PROGRESS_COLUMNS if c in df}
    st.dataframe(df, hide_index=True, width="stretch", column_config=config)


def employee_directory(s, user: CurrentUser, key: str, query: str = "", department: str = "") -> dict | None:
    """Backend-driven employee table: search, department filter and pages, all computed in SQL
    with the logged-in user's scope (HR: everyone, manager: their team, employee: no directory).
    The count line always says how much of the total is on screen, so a page is never mistaken
    for the full list. Returns the filters in use, or None when there is no directory."""
    from app.services import employees

    if user.role == Role.EMPLOYEE:
        return None
    pkey, qkey, dkey, nkey = f"{key}-page", f"{key}-q", f"{key}-dept", f"{key}-size"
    st.session_state.setdefault(qkey, query)
    depts = ["All", *employees.visible_departments(s, user)]
    if dkey not in st.session_state:
        st.session_state[dkey] = next((d for d in depts if d.lower() == department.lower()), "All")
    st.session_state.setdefault(nkey, 25)
    st.session_state.setdefault(pkey, 1)

    def back_to_first_page():
        st.session_state[pkey] = 1

    with st.container(border=True):
        row = st.container(horizontal=True, vertical_alignment="bottom")
        row.text_input("Search", key=qkey, placeholder="Name, code or designation", on_change=back_to_first_page)
        row.selectbox("Department", depts, key=dkey, on_change=back_to_first_page)
        row.selectbox("Rows per page", [25, 50, 100], key=nkey, on_change=back_to_first_page)
        q, dept = st.session_state[qkey], st.session_state[dkey]
        res = employees.search_employees_page(s, user, q or None, None if dept == "All" else dept,
                                              st.session_state[pkey], st.session_state[nkey])
        st.session_state[pkey] = res["page"]  # clamp after filters shrink the result
        noun = "employee" if res["total"] == 1 else "employees"
        if res["total"] == 0:
            st.info("No employees match these filters.")
        elif res["complete"]:
            st.caption(f"Showing all {res['total']} of {res['total']} {noun}")
        else:
            st.caption(f"Showing {res['showing']} {noun} · page {res['page']} of {res['pages']}")
        if res["employees"]:
            rows = [employees.to_dict(e) for e in res["employees"]]
            df = pd.DataFrame(rows)[["emp_code", "full_name", "designation", "department", "manager", "email"]]
            df.columns = ["Code", "Name", "Designation", "Department", "Manager", "Email"]
            st.dataframe(df, hide_index=True, alt="Employee directory")
        if res["pages"] > 1:
            nav = st.container(horizontal=True, vertical_alignment="bottom")
            if nav.button("Previous", key=f"{key}-prev", icon=":material/chevron_left:", disabled=res["page"] == 1):
                st.session_state[pkey] = res["page"] - 1
                st.rerun()
            if nav.button("Next", key=f"{key}-next", icon=":material/chevron_right:", disabled=not res["has_more"]):
                st.session_state[pkey] = res["page"] + 1
                st.rerun()
    return {"query": q, "department": None if dept == "All" else dept}
