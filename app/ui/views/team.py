import streamlit as st

from app.services import training
from app.ui.common import current_user, db, table

user = current_user()
st.title("My team", icon=":material/groups:")
st.caption("Training progress for everyone who reports to you, and completions waiting for your approval.")

if msg := st.session_state.pop("flash", None):
    st.success(msg, icon=":material/check_circle:")

with db() as s:
    team = training.team_members(s, user)
    table(training.team_summary(s, user),
          {"emp_code": "Code", "full_name": "Employee", "designation": "Designation", "total": "Total",
           "completed": "Completed", "pending": "Pending", "overdue": "Overdue",
           "pending_approval": "Awaiting approval"})

    if team:
        st.subheader("Member training status", icon=":material/person_search:")
        emp = st.selectbox("Team member", team, format_func=lambda e: f"{e.full_name} ({e.emp_code})")
        stt = training.training_status(s, user, emp)
        table(stt["overdue"] + stt["pending"] + stt["pending_approval"] + stt["completed"],
              {"code": "Code", "title": "Course", "status": "Status", "progress_pct": "Progress %", "due_date": "Due"})

    st.subheader("Completion approvals", icon=":material/hourglass_top:")
    pend = training.pending_approvals(s, user)
    if not pend:
        st.caption("No approvals waiting. You're all caught up.")
    for a in pend:
        box = st.container(border=True, horizontal=True, vertical_alignment="center")
        box.markdown(f"**{a.employee.full_name}** completed **{a.course.code} · {a.course.title}**  \n"
                     ":orange-badge[:material/hourglass_top: Awaiting approval]", width="stretch")
        if box.button("Approve", key=f"ap{a.id}", type="primary", icon=":material/check:"):
            training.decide_approval(s, user, a.id, True)
            st.session_state.flash = f"Approved {a.course.code} for {a.employee.full_name}."
            st.rerun()
        if box.button("Reject", key=f"rj{a.id}", icon=":material/undo:"):
            training.decide_approval(s, user, a.id, False, "Please review and resubmit.")
            st.session_state.flash = f"Sent {a.course.code} back to {a.employee.full_name}."
            st.rerun()
