import streamlit as st

from app.db.models import Employee
from app.services import training
from app.ui.common import STATUS_BADGE, current_user, db

user = current_user()
st.title("My training", icon=":material/school:")
st.caption("Track your courses, update progress and submit completed courses for approval.")

if msg := st.session_state.pop("flash", None):
    st.success(msg, icon=":material/check_circle:")

with db() as s:
    me = s.get(Employee, user.employee_id)
    stt = training.training_status(s, user, me)
    with st.container(horizontal=True):
        st.metric("Total", stt["total"], icon=":material/menu_book:", border=True)
        st.metric("Completed", len(stt["completed"]), icon=":material/task_alt:", border=True)
        st.metric("In progress / assigned", len(stt["pending"]), icon=":material/autorenew:", border=True)
        st.metric("Overdue", len(stt["overdue"]), icon=":material/error:", border=True)
        st.metric("Completion", f'{stt["completion_rate_pct"]}%', icon=":material/trending_up:", border=True)

    tabs = st.tabs([f":material/error: Overdue ({len(stt['overdue'])})",
                    f":material/autorenew: Pending ({len(stt['pending'])})",
                    f":material/hourglass_top: Awaiting approval ({len(stt['pending_approval'])})",
                    f":material/task_alt: Completed ({len(stt['completed'])})"])
    for tab, key, editable in zip(tabs, ["overdue", "pending", "pending_approval", "completed"],
                                  [True, True, False, False]):
        with tab:
            if not stt[key]:
                st.caption("Nothing here.")
            for r in stt[key]:
                with st.container(border=True):
                    a, b = st.columns([3, 2])
                    a.markdown(f'**{r["code"]} · {r["title"]}**  \n{STATUS_BADGE.get(r["status"], r["status"])} · due {r["due_date"]}')
                    a.progress(r["progress_pct"] / 100, text=f'{r["progress_pct"]}%')
                    if editable:
                        pct = b.slider("Progress %", 0, 100, r["progress_pct"], step=10, key=f'sl{r["id"]}')
                        x, y = b.columns(2)
                        if x.button("Save", key=f'sv{r["id"]}', icon=":material/save:", width="stretch"):
                            training.update_progress(s, user, r["id"], pct)
                            st.session_state.flash = f'Progress saved for {r["code"]}.'
                            st.rerun()
                        if y.button("Submit", key=f'sb{r["id"]}', type="primary", icon=":material/send:",
                                    width="stretch", help="Mark complete and send to your manager"):
                            training.submit_for_approval(s, user, r["id"])
                            st.session_state.flash = f'{r["code"]} submitted for manager approval.'
                            st.rerun()
