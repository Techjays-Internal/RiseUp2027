import json
import uuid

import streamlit as st
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.types import Command

from app.agent.graph import build_agent, run_config
from app.agent.trace import traced_invoke
from app.config import get_settings
from app.db.models import Role
from app.ui.common import current_user

EXAMPLES = {
    Role.HR_ADMIN: ["Add a new employee named Raj Kumar. He is joining as a Java Developer in the "
                    "Engineering department. His manager is Priya.",
                    "Show all employees in the QA department.",
                    "Change Meera Pillai's designation to Senior DevOps Engineer.",
                    "Recommend mandatory courses for Meera Pillai."],
    Role.MANAGER: ["Show all employees reporting to me.",
                   "Assign Spring Boot and SQL training to Arjun.",
                   "Show me Lakshmi's training status."],
    Role.EMPLOYEE: ["Show my pending mandatory courses.",
                    "Which courses are overdue?",
                    "Show my completed training courses."],
}

user = current_user()
s = get_settings()

# One agent + conversation per logged-in user (kept across page reruns).
if st.session_state.get("agent_user") != user.user_id:
    try:
        st.session_state.agent = build_agent(user)
    except RuntimeError as e:  # e.g. no API key in .env yet
        st.title("🤖 AI Training Assistant")
        st.error(f"The AI assistant is not set up: {e}. Copy .env.example to .env, add your key, "
                 "and restart the app. All other pages work without it.")
        st.stop()
    st.session_state.agent_user = user.user_id
    st.session_state.thread_id = uuid.uuid4().hex
agent = st.session_state.agent
cfg = run_config(st.session_state.thread_id)

head, btn = st.columns([5, 1])
head.title("🤖 AI Training Assistant")
head.caption(f"Model: `{s.llm_provider} / {s.llm_model}` · Changes always ask for your confirmation.")
if btn.button("🆕 New chat", use_container_width=True):
    st.session_state.thread_id = uuid.uuid4().hex
    st.rerun()


def run(payload):
    """Call the agent (recording a trace) and show friendly errors instead of crashing."""
    label = payload["messages"][0][1] if isinstance(payload, dict) else f"[resume] {payload.resume}"
    try:
        with st.spinner("🤔 Thinking…"):
            _, trace = traced_invoke(agent, payload, cfg, user.username, label)
        st.session_state.setdefault("traces", []).append(trace)
    except Exception as e:  # network / API / model errors
        st.session_state.chat_error = f"The assistant could not complete the request: {e}"
    st.rerun()


def render_traces():
    traces = [t for t in st.session_state.get("traces", []) if t.get("user") == user.username]
    if not traces:
        return
    tot = {k: sum(t["totals"][k] for t in traces) for k in ("input_tokens", "output_tokens", "cost_usd")}
    with st.expander(f"🔍 Trace · {len(traces)} runs · {tot['input_tokens'] + tot['output_tokens']:,} tokens · "
                     f"${tot['cost_usd']:.4f}"):
        for t in reversed(traces[-5:]):
            T = t["totals"]
            st.markdown(f"**{t['input'][:80]}** — {T['latency_ms'] / 1000:.1f}s · {T['model_calls']} model calls · "
                        f"{T['tool_calls']} tool calls · ${T['cost_usd']:.4f} · `{t['outcome']}`")
            rows = []
            for i, s in enumerate(t["steps"], 1):
                if s["type"] == "model_call":
                    did = ", ".join(c["name"] for c in s["tool_calls"]) or "answer"
                    rows.append({"#": i, "step": "🧠 model", "detail": f"→ {did}", "ms": s["latency_ms"],
                                 "tokens": f"{s['input_tokens']}+{s['output_tokens']}", "cost $": s["cost_usd"]})
                elif s["type"] == "tool_call":
                    rows.append({"#": i, "step": "🔧 tool", "detail": f"{s['name']} → {s['result'][:90]}",
                                 "ms": s["latency_ms"], "tokens": "", "cost $": None})
            st.dataframe(rows, hide_index=True, use_container_width=True)
            if t.get("file"):
                st.caption(f"Saved: `{t['file']}`")


def tool_name_map(messages):
    return {tc["id"]: tc["name"] for m in messages if isinstance(m, AIMessage) for tc in m.tool_calls}


def render_history(messages):
    names = tool_name_map(messages)
    for m in messages:
        if isinstance(m, HumanMessage):
            st.chat_message("user").markdown(m.content)
        elif isinstance(m, AIMessage):
            with st.chat_message("assistant"):
                for tc in m.tool_calls:
                    args = ", ".join(f"{k}={v!r}" for k, v in tc["args"].items())
                    st.caption(f"🔧 Using tool **{tc['name']}**({args})")
                if m.text:
                    st.markdown(m.text)
        elif isinstance(m, ToolMessage):
            name = names.get(m.tool_call_id, "tool")
            failed = m.content.startswith(("ERROR", "CANCELLED"))
            with st.chat_message("assistant", avatar="📦"):
                with st.expander(f"{'⚠️' if failed else '✅'} Result of {name}", expanded=False):
                    try:
                        st.json(json.loads(m.content), expanded=2)
                    except ValueError:
                        st.write(m.content)


def render_confirmation(p):
    with st.chat_message("assistant", avatar="⏸️"):
        with st.container(border=True):
            st.markdown(f"#### {p['title']}")
            if p["action"] == "create_employee":
                d = p["details"]
                st.table({"Field": ["Full name", "Designation", "Department", "Manager", "Email", "Joining date"],
                          "Value": [d["full_name"], d["designation"], d["department"], d["manager_name"],
                                    d["email"], d["date_of_joining"]]})
                resume = {"approved": True}
            elif p["action"] == "update_employee":
                st.table({"Field": [c["field"].title() for c in p["changes"]],
                          "Current": [c["old"] or "—" for c in p["changes"]],
                          "New": [c["new"] for c in p["changes"]]})
                resume = {"approved": True}
            else:
                st.caption("Untick any course you don't want to assign.")
                selected = []
                for o in p["options"]:
                    tag = " · mandatory" if o.get("mandatory") else ""
                    if st.checkbox(f"**{o['code']}** · {o['title']}{tag} (due {o['due_date']})",
                                   value=True, key=f"opt-{st.session_state.thread_id}-{o['code']}"):
                        selected.append(o["code"])
                for sk in p.get("skipped", []):
                    st.caption(f"Skipped {sk['course']}: {sk['reason']}")
                resume = {"approved": True, "selected": selected}
            c1, c2, _ = st.columns([1, 1, 3])
            if c1.button("✅ Confirm", type="primary", use_container_width=True,
                         disabled=p["action"] == "assign_courses" and not resume["selected"]):
                run(Command(resume=resume))
            if c2.button("❌ Cancel", use_container_width=True):
                run(Command(resume={"approved": False}))


state = agent.get_state(cfg)
messages = state.values.get("messages", [])
pending = state.interrupts[0].value if state.interrupts else None

if not messages:
    st.markdown("**Try one of these:**")
    for ex in EXAMPLES[user.role]:
        if st.button(ex, key=ex):
            run({"messages": [("user", ex)]})

render_history(messages)
if pending:
    render_confirmation(pending)
if err := st.session_state.pop("chat_error", None):
    st.error(err)
render_traces()

prompt = st.chat_input("Waiting for your confirmation above…" if pending else "Ask about training…",
                       disabled=bool(pending))
if prompt:
    st.chat_message("user").markdown(prompt)
    run({"messages": [("user", prompt)]})
