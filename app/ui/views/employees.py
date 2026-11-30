import streamlit as st
from sqlalchemy import select

from app.db.models import Employee, Role
from app.services import employees, training
from app.services.errors import ServiceError
from app.ui.common import current_user, db, table

NO_MANAGER = "— no manager —"
user = current_user()
st.title("👥 Employees")
if msg := st.session_state.pop("emp_flash", None):
    st.success(msg)


def edit_section(s, emp):
    """HR only: edit -> review the changes -> confirm. Nothing is saved before Confirm."""
    key = f"edit-{emp.emp_code}"
    with st.expander("✏️ Edit employee", expanded=key in st.session_state):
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
            if st.form_submit_button("Review changes"):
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
        if b1.button("✅ Confirm", type="primary", key=f"ok-{emp.emp_code}", use_container_width=True):
            employees.update_employee(s, user, emp, st.session_state.pop(key))
            st.session_state.emp_flash = f"Saved changes for {emp.full_name} ({emp.emp_code})."
            st.rerun()
        if b2.button("❌ Cancel", key=f"no-{emp.emp_code}", use_container_width=True):
            st.session_state.pop(key)
            st.rerun()


c1, c2 = st.columns([2, 1])
query = c1.text_input("Search by name, code or designation", placeholder="e.g. Arjun, E004, Developer")
with db() as s:
    dept = c2.selectbox("Department", ["All"] + employees.list_departments(s))
    rows = employees.search_employees(s, user, query or None, None if dept == "All" else dept)
    table([employees.to_dict(e) for e in rows],
          {"emp_code": "Code", "full_name": "Name", "designation": "Designation",
           "department": "Department", "manager": "Manager", "email": "Email"})

    if rows:
        st.subheader("Employee details")
        # Options are codes (plain strings), so we always use the live DB row from THIS session.
        by_code = {e.emp_code: e for e in rows}
        code = st.selectbox("Select employee", list(by_code),
                            format_func=lambda c: f"{by_code[c].full_name} ({c})")
        pick = by_code[code]
        stt = training.training_status(s, user, pick)
        c = st.columns(4)
        c[0].metric("Courses", stt["total"])
        c[1].metric("Completed", len(stt["completed"]))
        c[2].metric("Overdue", len(stt["overdue"]))
        c[3].metric("Completion", f'{stt["completion_rate_pct"]}%')
        table(stt["completed"] + stt["pending_approval"] + stt["pending"] + stt["overdue"],
              {"code": "Code", "title": "Course", "status": "Status", "progress_pct": "Progress %", "due_date": "Due"})
        if user.role == Role.HR_ADMIN:
            edit_section(s, pick)

st.caption("💡 Add new employees through the AI Assistant, e.g. *“Add Raj Kumar as a Java Developer in Engineering, manager Priya.”*")
