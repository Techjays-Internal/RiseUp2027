import streamlit as st

from app.db.models import Employee
from app.services import training
from app.ui.common import STATUS_ICON, current_user, db

user = current_user()
st.title("🎓 My Training")

if msg := st.session_state.pop("flash", None):
    st.success(msg)

with db() as s:
    me = s.get(Employee, user.employee_id)
    stt = training.training_status(s, user, me)
    c = st.columns(5)
    c[0].metric("Total", stt["total"])
    c[1].metric("Completed", len(stt["completed"]))
    c[2].metric("In progress / assigned", len(stt["pending"]))
    c[3].metric("Overdue", len(stt["overdue"]))
    c[4].metric("Completion", f'{stt["completion_rate_pct"]}%')

    tabs = st.tabs([f"⚠️ Overdue ({len(stt['overdue'])})", f"🔵 Pending ({len(stt['pending'])})",
                    f"⏳ Awaiting approval ({len(stt['pending_approval'])})", f"✅ Completed ({len(stt['completed'])})"])
    for tab, key, editable in zip(tabs, ["overdue", "pending", "pending_approval", "completed"],
                                  [True, True, False, False]):
        with tab:
            if not stt[key]:
                st.info("Nothing here.")
            for r in stt[key]:
                with st.container(border=True):
                    a, b = st.columns([3, 2])
                    a.markdown(f'**{r["code"]} · {r["title"]}**  \n{STATUS_ICON.get(r["status"], r["status"])} · due {r["due_date"]}')
                    a.progress(r["progress_pct"] / 100, text=f'{r["progress_pct"]}%')
                    if editable:
                        pct = b.slider("Progress %", 0, 100, r["progress_pct"], step=10, key=f'sl{r["id"]}')
                        x, y = b.columns(2)
                        if x.button("Save", key=f'sv{r["id"]}'):
                            training.update_progress(s, user, r["id"], pct)
                            st.session_state.flash = f'Progress saved for {r["code"]}.'
                            st.rerun()
                        if y.button("Submit ✔", key=f'sb{r["id"]}', help="Mark complete and send to your manager"):
                            training.submit_for_approval(s, user, r["id"])
                            st.session_state.flash = f'{r["code"]} submitted for manager approval.'
                            st.rerun()
