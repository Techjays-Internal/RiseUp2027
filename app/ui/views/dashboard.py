import streamlit as st

from app.db.models import Role
from app.services import training
from app.ui.common import ROLE_BADGE, ROLE_CAN, ROLE_LABEL, current_user, db, table

# Metric name from the service -> (label on screen, Material icon)
METRICS = {"Total Employees": ("Employees", ":material/groups:"),
           "Available Courses": ("Available courses", ":material/menu_book:"),
           "Active Assignments": ("Active assignments", ":material/assignment:"),
           "Completed Courses": ("Completed", ":material/task_alt:"),
           "Pending Approvals": ("Awaiting approval", ":material/hourglass_top:"),
           "Overdue Courses": ("Overdue", ":material/error:")}

user = current_user()
ROLE_BADGE_MD = {r: f":{c}-badge[{icon} {ROLE_LABEL[r]}]" for r, (c, icon) in ROLE_BADGE.items()}
st.title("Dashboard", icon=":material/dashboard:")
scope = {Role.HR_ADMIN: "Organisation-wide overview", Role.MANAGER: "Your team at a glance",
         Role.EMPLOYEE: "Your training at a glance"}[user.role]
st.caption(f"{scope}.")

# Quick actions per role: (label, page file, icon). Paths match the pages registered in main.py.
ACTIONS = {
    Role.HR_ADMIN: [("Manage employees", "views/employees.py", ":material/badge:"),
                    ("Assign courses", "views/assign.py", ":material/assignment_add:")],
    Role.MANAGER: [("My team", "views/team.py", ":material/groups:"),
                   ("Assign courses", "views/assign.py", ":material/assignment_add:")],
    Role.EMPLOYEE: [("My training", "views/my_training.py", ":material/school:")],
}
with st.container(border=True):
    st.markdown(f"### Hi {user.display_name.split()[0]} :wave:")
    st.markdown(f"{ROLE_BADGE_MD[user.role]} {ROLE_CAN[user.role]}")
    st.caption("The quickest way to get anything done is to ask the AI assistant. "
               "It prepares the change and waits for your Confirm before saving.")
    with st.container(horizontal=True):
        if st.button("Ask the AI assistant", type="primary", icon=":material/smart_toy:"):
            st.switch_page("views/chat.py")
        for label, page, icon in ACTIONS[user.role]:
            if st.button(label, icon=icon, key=f"qa-{page}"):
                st.switch_page(page)
        if st.button("Browse courses", icon=":material/menu_book:"):
            st.switch_page("views/courses.py")

with db() as s:
    m = training.dashboard_metrics(s, user)
    if user.role == Role.MANAGER:
        m["Total Employees"] = len(training.team_members(s, user))
    labels = list(m)
    if user.role == Role.EMPLOYEE:
        labels.remove("Total Employees")
    with st.container(horizontal=True):
        for k in labels:
            label, icon = METRICS.get(k, (k, None))
            if k == "Total Employees" and user.role == Role.MANAGER:
                label = "Team members"
            st.metric(label, m[k], icon=icon, border=True)

    st.space("small")
    if user.role == Role.MANAGER:
        st.subheader("Team progress", icon=":material/trending_up:")
        table(training.team_summary(s, user),
              {"full_name": "Employee", "designation": "Designation", "total": "Total",
               "completed": "Completed", "pending": "Pending", "overdue": "Overdue",
               "pending_approval": "Awaiting approval"})
    elif user.role == Role.HR_ADMIN:
        from app.services import employees
        st.subheader("Training progress by employee", icon=":material/trending_up:")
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
        st.subheader("My courses", icon=":material/school:")
        stt = training.training_status(s, user, s.get(Employee, user.employee_id))
        table(stt["overdue"] + stt["pending"] + stt["pending_approval"] + stt["completed"],
              {"code": "Code", "title": "Course", "status": "Status", "progress_pct": "Progress %", "due_date": "Due"})
        st.caption("Update progress or submit a course on the **My training** page.")
