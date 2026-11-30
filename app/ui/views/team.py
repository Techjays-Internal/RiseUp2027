import streamlit as st

from app.services import training
from app.ui.common import current_user, db, table

user = current_user()
st.title("🧑‍🤝‍🧑 My Team")

if msg := st.session_state.pop("flash", None):
    st.success(msg)

with db() as s:
    team = training.team_members(s, user)
    table(training.team_summary(s, user),
          {"emp_code": "Code", "full_name": "Employee", "designation": "Designation", "total": "Total",
           "completed": "Completed", "pending": "Pending", "overdue": "Overdue",
           "pending_approval": "Awaiting approval"})

    if team:
        st.subheader("Member training status")
        emp = st.selectbox("Team member", team, format_func=lambda e: f"{e.full_name} ({e.emp_code})")
        stt = training.training_status(s, user, emp)
        table(stt["overdue"] + stt["pending"] + stt["pending_approval"] + stt["completed"],
              {"code": "Code", "title": "Course", "status": "Status", "progress_pct": "Progress %", "due_date": "Due"})

    st.subheader("⏳ Completion approvals")
    pend = training.pending_approvals(s, user)
    if not pend:
        st.info("No approvals waiting.")
    for a in pend:
        c1, c2, c3 = st.columns([4, 1, 1])
        c1.markdown(f"**{a.employee.full_name}** completed **{a.course.code} · {a.course.title}**")
        if c2.button("Approve", key=f"ap{a.id}", type="primary"):
            training.decide_approval(s, user, a.id, True)
            st.session_state.flash = f"Approved {a.course.code} for {a.employee.full_name}."
            st.rerun()
        if c3.button("Reject", key=f"rj{a.id}"):
            training.decide_approval(s, user, a.id, False, "Please review and resubmit.")
            st.session_state.flash = f"Sent {a.course.code} back to {a.employee.full_name}."
            st.rerun()
