import streamlit as st
from sqlalchemy import select

from app.db.models import Employee, Role
from app.services import employees, training
from app.services.errors import ServiceError
from app.ui.common import current_user, db, employee_directory, table

NO_MANAGER = "— no manager —"
user = current_user()
st.title("Employees", icon=":material/badge:")
st.caption("Search the directory, view anyone's training, and edit employee records.")
if msg := st.session_state.pop("emp_flash", None):
    st.success(msg, icon=":material/check_circle:")


def edit_section(s, emp):
    """HR only: edit -> review the changes -> confirm. Nothing is saved before Confirm."""
    key = f"edit-{emp.emp_code}"
    with st.expander("Edit employee", icon=":material/edit:", expanded=key in st.session_state):
        managers = [m for m in s.scalars(select(Employee).where(Employee.is_active, Employee.id != emp.id)
                                         .order_by(Employee.full_name))]
        names = [NO_MANAGER] + [m.full_name for m in managers]
        cur = names.index(emp.manager.full_name) if emp.manager and emp.manager.full_name in names else 0
        with st.form(f"form-{emp.emp_code}"):
            c1, c2 = st.columns(2)
            designation = c1.text_input("Designation", emp.designation)
            department = c2.text_input("Department", emp.department)
            manager = c1.selectbox("Manager", names, index=cur)
            email = c2.text_input("Email", emp.email)
            if st.form_submit_button("Review changes", icon=":material/fact_check:"):
                st.session_state[key] = {"designation": designation, "department": department,
                                         "manager_name": "" if manager == NO_MANAGER else manager,
                                         "email": email}

        changes = st.session_state.get(key)
        if not changes:
            return
        try:
            plan = employees.plan_employee_update(s, user, emp, changes)
        except ServiceError:
            st.session_state.pop(key)  # don't keep showing the same error on every rerun
            raise  # db() turns it into a friendly warning
        st.markdown("**Please confirm these changes:**")
        st.table({"Field": [r["field"].title() for r in plan],
                  "Current": [r["old"] or "—" for r in plan],
                  "New": [r["new"] for r in plan]})
        b1, b2, _ = st.columns([1, 1, 3])
        if b1.button("Confirm", type="primary", key=f"ok-{emp.emp_code}", width="stretch",
                     icon=":material/check:"):
            employees.update_employee(s, user, emp, st.session_state.pop(key))
            st.session_state.emp_flash = f"Saved changes for {emp.full_name} ({emp.emp_code})."
            st.rerun()
        if b2.button("Cancel", key=f"no-{emp.emp_code}", width="stretch", icon=":material/close:"):
            st.session_state.pop(key)
            st.rerun()


with db() as s:
    # Backend-driven directory: search, filter and pages run in SQL within the user's scope.
    filters = employee_directory(s, user, key="emp-dir") or {"query": "", "department": None}
    rows = employees.search_employees(s, user, filters["query"] or None, filters["department"])

    if rows:
        st.subheader("Employee details", icon=":material/person_search:")
        # Options are codes (plain strings), so we always use the live DB row from THIS session.
        by_code = {e.emp_code: e for e in rows}
        code = st.selectbox("Select employee", list(by_code),
                            format_func=lambda c: f"{by_code[c].full_name} ({c})")
        pick = by_code[code]
        stt = training.training_status(s, user, pick)
        with st.container(horizontal=True):
            st.metric("Courses", stt["total"], icon=":material/menu_book:", border=True)
            st.metric("Completed", len(stt["completed"]), icon=":material/task_alt:", border=True)
            st.metric("Overdue", len(stt["overdue"]), icon=":material/error:", border=True)
            st.metric("Completion", f'{stt["completion_rate_pct"]}%', icon=":material/trending_up:", border=True)
        table(stt["completed"] + stt["pending_approval"] + stt["pending"] + stt["overdue"],
              {"code": "Code", "title": "Course", "status": "Status", "progress_pct": "Progress %", "due_date": "Due"})
        if user.role == Role.HR_ADMIN:
            edit_section(s, pick)

st.caption(":material/lightbulb: Add new employees through the AI Assistant, e.g. *“Add Raj Kumar as a Java Developer in Engineering, manager Priya.”*")
