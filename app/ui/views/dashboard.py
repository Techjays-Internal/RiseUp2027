import streamlit as st

from app.db.models import Role
from app.services import training
from app.ui.common import current_user, db, table

user = current_user()
st.title("📊 Dashboard")
scope = {Role.HR_ADMIN: "Organisation-wide", Role.MANAGER: "Your team", Role.EMPLOYEE: "Your training"}[user.role]
st.caption(scope)

with db() as s:
    m = training.dashboard_metrics(s, user)
    if user.role == Role.MANAGER:
        m["Total Employees"] = len(training.team_members(s, user))
    labels = list(m)
    if user.role == Role.EMPLOYEE:
        labels.remove("Total Employees")
    cols = st.columns(len(labels))
    for col, k in zip(cols, labels):
        col.metric(k.replace("Total Employees", "Team Members" if user.role == Role.MANAGER else k), m[k])

    st.divider()
    if user.role == Role.MANAGER:
        st.subheader("Team progress")
        table(training.team_summary(s, user),
              {"full_name": "Employee", "designation": "Designation", "total": "Total",
               "completed": "Completed", "pending": "Pending", "overdue": "Overdue",
               "pending_approval": "Awaiting approval"})
    elif user.role == Role.HR_ADMIN:
        from app.services import employees
        st.subheader("Training progress by employee")
        rows = []
        for e in employees.search_employees(s, user):
            st_ = training.training_status(s, user, e)
            if st_["total"]:
                rows.append({"Employee": e.full_name, "Department": e.department,
                             "Total": st_["total"], "Completed": len(st_["completed"]),
                             "Overdue": len(st_["overdue"]), "Completion %": st_["completion_rate_pct"]})
        table(rows)
    else:
        from app.db.models import Employee
        st.subheader("My courses")
        stt = training.training_status(s, user, s.get(Employee, user.employee_id))
        table(stt["overdue"] + stt["pending"] + stt["pending_approval"] + stt["completed"],
              {"code": "Code", "title": "Course", "status": "Status", "progress_pct": "Progress %", "due_date": "Due"})
        st.caption("Update progress or submit a course on the **My Training** page.")
