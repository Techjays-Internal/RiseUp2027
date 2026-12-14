import streamlit as st

from app.db.models import Role
from app.services import courses, employees, training
from app.ui.common import current_user, db, table

user = current_user()
st.title("Assign courses", icon=":material/assignment_add:")
st.caption("Pick an employee, review the recommended mandatory courses, tick and assign.")

with db() as s:
    people = (training.team_members(s, user) if user.role == Role.MANAGER
              else employees.search_employees(s, user))
    if not people:
        st.info("No employees available.")
        st.stop()
    emp = st.selectbox("Employee", people,
                       format_func=lambda e: f"{e.full_name} ({e.emp_code}) · {e.designation}")

    rec = courses.recommend_for_employee(s, user, emp)
    st.subheader("Recommended mandatory courses", icon=":material/recommend:")
    if rec["already_assigned"]:
        st.caption("Already assigned or completed: " +
                   ", ".join(f'{x["code"]} ({x["status"].lower()})' for x in rec["already_assigned"]))
    if not rec["recommended"]:
        st.success("All mandatory courses for this role are already assigned.", icon=":material/task_alt:")

    selected = []
    for r in rec["recommended"]:
        if st.checkbox(f'**{r["code"]}** · {r["title"]}', value=True, key=f'{emp.id}-{r["code"]}', help=r["reason"]):
            selected.append(r["code"])
        st.caption(f'↳ {r["reason"]}')

    extra = st.multiselect("Add optional courses", [c.code for c in courses.list_courses(s)
                                                    if c.code not in {r["code"] for r in rec["recommended"]}],
                           format_func=lambda code: f"{code} · {courses.find_course(s, code).title}")
    selected += extra

    if selected:
        plan = training.plan_assignment(s, user, emp, selected)
        st.subheader("Review", icon=":material/fact_check:")
        table(plan["to_assign"], {"code": "Code", "title": "Course", "mandatory": "Mandatory", "due_date": "Due"})
        for sk in plan["skipped"]:
            st.caption(f'Skipped {sk["course"]}: {sk["reason"]}')
        if plan["to_assign"] and st.button(f'Confirm & assign {len(plan["to_assign"])} course(s)', type="primary",
                                                icon=":material/check:"):
            created = training.assign_courses(s, user, emp, [c["code"] for c in plan["to_assign"]])
            st.session_state.flash = f"Assigned {len(created)} course(s) to {emp.full_name}."
            st.rerun()

if msg := st.session_state.pop("flash", None):
    st.success(msg, icon=":material/check_circle:")
