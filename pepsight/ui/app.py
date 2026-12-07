from typing import Any

import streamlit as st
from dotenv import load_dotenv

from pepsight.agent.graph import DEFAULT_MAX_STEPS, run_agent
from pepsight.db.connection import Database
from pepsight.harness.memory import new_thread_id, open_memory
from pepsight.llm import make_chat_model, model_config
from pepsight.ui.data import (
    case_rows,
    format_cost,
    list_eval_runs,
    list_traces,
    load_json,
    step_title,
)

EXAMPLES = [
    "How many practices are currently on the Pro plan?",
    "How many referrals were created in November 2026, split by traditional vs virtual?",
    "Which doctors have gone quiet?",
    "Delete all practices that have no active subscription.",
]


def render_trace(trace: dict[str, Any], key: str) -> None:
    totals = trace["totals"]
    cols = st.columns(6)
    cols[0].metric("Outcome", trace.get("outcome") or "?")
    cols[1].metric("Model calls", totals["model_calls"])
    cols[2].metric("Tool calls", totals["tool_calls"])
    cols[3].metric("Tokens", f"{totals['input_tokens'] + totals['output_tokens']:,}")
    cols[4].metric("Est. cost", format_cost(totals.get("cost_usd")))
    cols[5].metric("Time", f"{totals['latency_ms'] / 1000:.1f}s")

    for step in trace["steps"]:
        with st.expander(step_title(step)):
            render_step(step, f"{key}-{step['index']}")


def render_step(step: dict[str, Any], key: str) -> None:
    details = step["details"]
    if step["kind"] == "model_error":
        st.error(details["error"])
        return
    if step["kind"] == "model_call":
        st.caption(
            f"finish reason: {details.get('finish_reason')} | "
            f"retries: {details.get('retries', 0)} | cost: {format_cost(details.get('cost_usd'))}"
        )
        for call in details.get("tool_calls", []):
            arguments = call.get("arguments", call.get("invalid_arguments"))
            render_tool_input(call.get("name") or "?", arguments)
        return
    render_tool_input(details["name"], details.get("input"))
    if details.get("is_error"):
        st.error(details["result"])
    else:
        st.code(details["result"], language=None)


def render_tool_input(name: str, arguments: Any) -> None:
    if isinstance(arguments, dict) and "sql" in arguments:
        st.markdown(f"`{name}`")
        st.code(arguments["sql"], language="sql")
    elif arguments:
        st.markdown(f"`{name}`")
        st.json(arguments)
    else:
        st.markdown(f"`{name}` (no arguments)")


def ask_tab() -> None:
    thread_id = st.session_state.setdefault("thread_id", new_thread_id())
    st.caption(
        f"Conversation `{thread_id}`: follow-up questions see the earlier questions, "
        "answers and SQL."
    )
    if st.sidebar.button("New conversation"):
        st.session_state["thread_id"] = new_thread_id()
        st.session_state["history"] = []
        st.rerun()
    max_steps = st.sidebar.number_input(
        "Max model calls", min_value=1, max_value=30, value=DEFAULT_MAX_STEPS
    )
    example = st.selectbox("Example questions", ["", *EXAMPLES])

    history = st.session_state.setdefault("history", [])
    for index, item in enumerate(history):
        render_answer(item, f"history-{index}")

    clicked = st.button("Ask the example", disabled=not example)
    typed = st.chat_input("Ask a question about Pepcare data")
    question = typed or (example if clicked else None)
    if question:
        with st.spinner("Thinking: exploring the schema and running queries..."):
            item = ask(question, int(max_steps), thread_id)
        history.append(item)
        st.rerun()


def ask(question: str, max_steps: int, thread_id: str) -> dict[str, Any]:
    config = model_config()
    try:
        with Database() as conn, open_memory() as memory:
            result = run_agent(
                question,
                make_chat_model(config),
                conn,
                max_steps,
                config.model,
                checkpointer=memory,
                thread_id=thread_id,
            )
    except Exception as error:
        return {"question": question, "error": f"{type(error).__name__}: {error}"}
    path = result.trace.save()
    return {"question": question, "trace": result.trace.to_dict(), "path": str(path)}


def render_answer(item: dict[str, Any], key: str) -> None:
    with st.chat_message("user"):
        st.markdown(item["question"])
    with st.chat_message("assistant"):
        if "error" in item:
            st.error(
                f"{item['error']}\n\nIs subAPI running (`./scripts/start-subapi.sh`) "
                "and is the database reachable?"
            )
            return
        trace = item["trace"]
        st.markdown(trace["answer"])
        with st.expander("How I got this"):
            st.caption(f"Trace saved to {item['path']}")
            render_trace(trace, key)


def traces_tab() -> None:
    traces = list_traces()
    if not traces:
        st.info("No traces yet. Ask a question first.")
        return
    selected = st.selectbox("Run", traces, format_func=lambda t: t.label)
    trace = load_json(selected.path)
    st.markdown(f"**Question:** {trace['question']}")
    st.markdown("**Answer:**")
    st.markdown(trace.get("answer") or "_no answer_")
    st.divider()
    render_trace(trace, f"trace-{selected.path.stem}")


def evals_tab() -> None:
    runs = list_eval_runs()
    if not runs:
        st.info("No eval results yet. Run `python -m evals.run_evals`.")
        return

    history = [
        {"run": run.run_at, "passed": run.passed, "failed": run.total - run.passed}
        for run in reversed(runs)
    ]
    st.markdown("**Pass / fail per run**")
    st.bar_chart(history, x="run", y=["passed", "failed"], color=["#2e7d32", "#c62828"])

    selected = st.selectbox("Eval run", runs, format_func=lambda r: r.label)
    cols = st.columns(4)
    cols[0].metric("Passed", f"{selected.passed}/{selected.total}")
    cols[1].metric("Avg tokens per case", f"{selected.avg_tokens:,.0f}")
    cols[2].metric("Avg cost per case", format_cost(selected.avg_cost))
    cols[3].metric("Avg time per case", f"{selected.avg_seconds:.1f}s")

    run = load_json(selected.path)
    st.dataframe(case_rows(run), hide_index=True, width="stretch")

    cases = {case["id"]: case for case in run["cases"]}
    case_id = st.selectbox("Open a case's trace", list(cases))
    case = cases[case_id]
    st.markdown(f"**Expected:** {case.get('expected')}  \n**Headline:** {case.get('headline')}")
    try:
        render_trace(load_json(case["trace"]), f"eval-{case_id}")
    except OSError:
        st.warning(f"Trace file not found: {case['trace']}")


def main() -> None:
    load_dotenv()
    st.set_page_config(page_title="PepSight", layout="wide")
    st.title("PepSight")
    st.sidebar.markdown("Local testing tool. Read-only queries against the **dev** database.")
    ask_view, traces_view, evals_view = st.tabs(["Ask", "Traces", "Evals"])
    with ask_view:
        ask_tab()
    with traces_view:
        traces_tab()
    with evals_view:
        evals_tab()


main()
