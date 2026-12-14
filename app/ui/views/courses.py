import streamlit as st
from sqlalchemy import select

from app.db.models import MandatoryCourseRule
from app.services import courses
from app.ui.common import current_user, db, table

current_user()
st.title("Course catalogue", icon=":material/menu_book:")
st.caption("Every course on offer, and the rules that decide which ones are mandatory for each role.")

with db() as s:
    all_courses = courses.list_courses(s)
    cats = sorted({c.category for c in all_courses})
    pick = st.segmented_control("Category", ["All"] + cats, default="All")
    shown = [c for c in all_courses if pick in (None, "All") or c.category == pick]
    table([courses.to_dict(c) for c in shown],
          {"code": "Code", "title": "Title", "category": "Category",
           "duration_hours": "Hours", "description": "Description"})

    st.subheader("Mandatory course rules", icon=":material/rule:")
    st.caption("Blank department/designation means the rule applies to everyone.")
    rules = s.scalars(select(MandatoryCourseRule)).all()
    table([{"Course": f"{r.course.code} · {r.course.title}", "Department": r.department or "— any —",
            "Designation": r.designation or "— any —", "Reason": r.reason} for r in rules])
