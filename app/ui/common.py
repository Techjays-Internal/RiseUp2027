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

STATUS_ICON = {"COMPLETED": "✅ Completed", "OVERDUE": "⚠️ Overdue", "PENDING_APPROVAL": "⏳ Pending approval",
               "IN_PROGRESS": "🔵 In progress", "ASSIGNED": "⚪ Assigned"}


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
        st.error(f"🔒 {e}")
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
        st.info("Nothing to show.")
        return
    df = pd.DataFrame(rows)
    if "status" in df:
        df["status"] = df["status"].map(lambda s: STATUS_ICON.get(s, s))
    if columns:
        df = df[[c for c in columns if c in df]].rename(columns=columns)
    st.dataframe(df, hide_index=True, use_container_width=True)
