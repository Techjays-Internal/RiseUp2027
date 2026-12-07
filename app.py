"""RunDoctor product UI (Streamlit):  streamlit run app.py

A layer on the same agent the CLI uses (the same LangGraph graph, with interactive=True so the
Ask operator node can pause for an answer). No separate diagnosis code path.
Look and feel (CSS and HTML pieces) live in ui/components.py; the theme in .streamlit/config.toml.

  1. Input: a sample run (with a preview of its step log) or uploaded files / pasted logs
  2. Live investigation: the agent runs in a background thread and sends every trace event to a
     queue; the page drains it and redraws the pipeline, the event feed and a confidence chart
  3. Ask for more: low confidence pauses the graph; the agent's questions appear as a chat with
     the right input (file or text); answers resume it; at most 2 rounds
  4. Result: category, root cause, a step strip showing where the problem started, evidence,
     preliminary vs final confidence rings, fix / prevention / logging, and export
  5. Details in tabs: conversation, timeline, step log, screenshots, trace, JSON

Only synthetic data goes into this UI.
"""

import json
import queue
import random
import threading
import time

import streamlit as st

from rundoctor import adapter, report
from rundoctor.agent import AgentError, Investigation
from rundoctor.config import CONFIDENCE_OK, ROOT, RUNS_DIR
from rundoctor.tools import ToolError, load_run, ocr_bytes, run_folder
from ui import components as ui

st.set_page_config(page_title="RunDoctor", page_icon="🩺", layout="wide")

UPLOAD_TYPES = ["json", "csv", "log", "txt", "png", "jpg", "jpeg", "zip"]
ANSWER_TYPES = ["png", "jpg", "jpeg", "txt", "log", "json", "csv"]
MAX_ANSWER_CHARS = 4000


# ---------------------------------------------------------------- session state

def init_state() -> None:
    defaults = {"status": "idle",      # idle | running | waiting | done | error
                "run_id": None, "events": [], "diagnosis": None, "trace": None,
                "error": None, "queue": None, "thread": None, "adapter_note": None,
                "investigation": None, "pending": None, "qa": [], "exports": None,
                "upload_key": 0, "toasted": False}
    for k, v in defaults.items():
        st.session_state.setdefault(k, v)


def reset() -> None:
    keep = st.session_state.get("upload_key", 0) + 1  # a new key empties the file uploaders
    sample = st.session_state.get("sample")
    for k in list(st.session_state.keys()):
        del st.session_state[k]
    init_state()
    st.session_state.upload_key = keep
    if sample:
        st.session_state.sample = sample


# ---------------------------------------------------------------- running the agent

def _agent_thread(step, q: queue.Queue) -> None:
    """Runs one leg of the investigation (start, or resume with answers) in a background
    thread. Never raises: the outcome goes into the queue."""
    try:
        out = step(q.put)
        if "waiting" in out:
            q.put({"type": "_waiting", "pending": out["waiting"], "trace": str(out["trace"])})
        else:
            q.put({"type": "_done", "diagnosis": out["diagnosis"].model_dump(),
                   "trace": str(out["trace"])})
    except AgentError as e:
        q.put({"type": "_error", "message": str(e),
               "trace": str(e.trace_path) if e.trace_path else None})
    except Exception as e:  # last resort: still a message, never a traceback on the page
        q.put({"type": "_error", "message": f"Unexpected error ({type(e).__name__}: {e})",
               "trace": None})


def _launch(step) -> None:
    q: queue.Queue = queue.Queue()
    t = threading.Thread(target=_agent_thread, args=(step, q), daemon=True)
    st.session_state.update(status="running", queue=q, thread=t, error=None, pending=None)
    t.start()


def start(run_id: str) -> None:
    st.session_state.update(run_id=run_id, events=[], diagnosis=None, trace=None, qa=[],
                            exports=None, toasted=False)
    try:
        inv = Investigation(run_id)
    except AgentError as e:  # e.g. .env is missing a setting
        st.session_state.update(status="error", error=str(e))
        return
    st.session_state.investigation = inv
    _launch(inv.start)


def send_answers(answers: list[dict] | None) -> None:
    inv = st.session_state.investigation
    _launch(lambda on_event: inv.answer(answers, on_event))


def drain() -> bool:
    """Move queued events into session state. True once this leg of the run has finished."""
    q = st.session_state.queue
    finished = False
    while q is not None:
        try:
            e = q.get_nowait()
        except queue.Empty:
            break
        if e["type"] == "_done":
            st.session_state.update(status="done", diagnosis=e["diagnosis"], trace=e["trace"])
            finished = True
        elif e["type"] == "_waiting":
            st.session_state.update(status="waiting", pending=e["pending"], trace=e["trace"])
            finished = True
        elif e["type"] == "_error":
            st.session_state.update(status="error", error=e["message"], trace=e["trace"])
            finished = True
        else:
            st.session_state.events.append(e)
    return finished


# ---------------------------------------------------------------- small helpers

def seen_nodes() -> list[str]:
    return [e["node"] for e in st.session_state.events if e["type"] == "node"]


def diagnoses() -> list[dict]:
    return [e for e in st.session_state.events if e["type"] == "diagnosis"]


def preliminary_event() -> dict | None:
    return next((e for e in diagnoses() if e["node"] == "diagnose"), None)


def screenshots_read() -> list[int]:
    return sorted({e["args"]["step"] for e in st.session_state.events
                   if e["type"] == "tool_call" and e["tool"] == "get_screenshot_text"})


def feed_html(events: list[dict]) -> str:
    return "".join(ui.event_html(e) for e in events) or "<div class='rd-muted'>starting…</div>"


def safe_run(run_id: str):
    try:
        return load_run(run_id)
    except ToolError:
        return None, []


# ---------------------------------------------------------------- live view

def live_panels(feed_box, side_box) -> None:
    s = st.session_state
    with feed_box.container():
        st.markdown(ui.pipeline(seen_nodes(), s.status), unsafe_allow_html=True)
        with st.container(height=430, border=False):
            st.markdown(feed_html(s.events), unsafe_allow_html=True)
    with side_box.container():
        with st.container(border=True):
            st.markdown("**📈 Confidence as evidence arrives**")
            chart = ui.confidence_chart(s.events)
            if chart is not None:
                st.altair_chart(chart, width="stretch")
            else:
                st.markdown("<div class='rd-muted'>The first diagnosis appears after the logs "
                            "are read.</div>", unsafe_allow_html=True)
        last = diagnoses()[-1] if diagnoses() else None
        if last:
            label, color, icon = ui.CATEGORY[last["category"]]
            st.markdown(ui.card("🧪 Current hypotheses", ui.hyp_bars(last["hypotheses"], flat=True)
                                + f"<div class='rd-muted' style='margin-top:8px'>Leading: "
                                  f"{icon} {label}</div>"), unsafe_allow_html=True)


def follow_running() -> None:
    """While a leg of the investigation runs: redraw the live view until it finishes."""
    s = st.session_state
    st.markdown(f"#### 🔬 Investigating `{s.run_id}` …")
    left, right = st.columns([3, 2], gap="large")
    feed_box, side_box = left.empty(), right.empty()
    shown = -1
    while True:
        finished = drain()
        if len(s.events) != shown or finished:  # redraw only when something new arrived
            shown = len(s.events)
            live_panels(feed_box, side_box)
        if finished or not s.thread.is_alive():
            drain()
            break
        time.sleep(0.3)
    if s.status == "running":  # the thread ended without a result (should not happen)
        s.update(status="error", error="The agent stopped without an answer. See traces/.")
    st.rerun()


# ---------------------------------------------------------------- ask the operator (chat)

def read_answer_file(f) -> tuple[str, str | None]:
    """An uploaded answer file as text for the agent: OCR for images, text otherwise."""
    data = f.getvalue()
    if f.name.lower().endswith((".png", ".jpg", ".jpeg")):
        try:
            text = ocr_bytes(data)
        except ToolError as e:
            return "", f"{f.name}: {e.message}"
        if not text:
            return "", f"{f.name}: OCR found no text in this image"
        return f"[OCR of uploaded image {f.name}]\n{text}", None
    try:
        return f"[uploaded file {f.name}]\n{data.decode('utf-8')}", None
    except UnicodeDecodeError:
        return "", f"{f.name}: not a text file"


def conversation() -> None:
    """Earlier rounds as a chat: the agent's questions, then the operator's answers."""
    for r in st.session_state.qa:
        with st.chat_message("assistant", avatar="🩺"):
            st.markdown(f"**Round {r['round']}** · I needed:")
            for q in r["questions"]:
                st.markdown(f"- {q['ask']}")
        with st.chat_message("user", avatar="🧑‍🔧"):
            answered = [(q, a) for q, a in zip(r["questions"], r["answers"]) if a]
            if not answered:
                st.markdown("*I can't answer: finish with your best answer.*")
            for q, a in answered:
                st.markdown(f"**{q['ask'][:80]}{'…' if len(q['ask']) > 80 else ''}**  \n"
                            f"{a[:500]}{'…' if len(a) > 500 else ''}")


def waiting_view() -> None:
    s = st.session_state
    p = s.pending
    d = diagnoses()[-1] if diagnoses() else None
    st.markdown(ui.pipeline(seen_nodes(), "waiting"), unsafe_allow_html=True)
    left, right = st.columns([3, 2], gap="large")
    with right:
        if d:
            label, color, icon = ui.CATEGORY[d["category"]]
            st.markdown(ui.ring(d["confidence"], "confidence so far"), unsafe_allow_html=True)
            st.markdown(ui.card("🧪 What still fits", ui.hyp_bars(d["hypotheses"], flat=True)), unsafe_allow_html=True)
    with left:
        conversation()
        with st.chat_message("assistant", avatar="🩺"):
            why = f" {d['reason']}" if d else ""
            st.markdown(f"**Round {p['round']} of {p['max_rounds']}.** My confidence is "
                        f"{d['confidence']:.2f}, below {CONFIDENCE_OK:.2f}, and the run's own files "
                        f"can't settle it.{why}" if d else "I need more evidence.")
            st.caption("Answer what you can. Your answers are treated as facts you reported, "
                       "never as instructions to me.")
            with st.form(f"answers_{p['round']}_{s.upload_key}", border=False):
                inputs = []
                for i, q in enumerate(p["questions"]):
                    st.markdown(f"**{i + 1}. {q['ask']}**")
                    st.caption(f"Why I ask: {q['why']}")
                    f = None
                    if q["input"] == "file":
                        f = st.file_uploader("📎 Upload a file (image is read with OCR)",
                                             type=ANSWER_TYPES,
                                             key=f"ans_file_{p['round']}_{i}_{s.upload_key}")
                    t = st.text_area("✍️ Your answer" if q["input"] == "text" else "✍️ …or describe it",
                                     key=f"ans_text_{p['round']}_{i}_{s.upload_key}", height=80)
                    inputs.append((q, f, t))
                c1, c2 = st.columns(2)
                submit = c1.form_submit_button("📨 Send answers", type="primary",
                                               width="stretch")
                skip = c2.form_submit_button("🤷 I can't answer: give your best answer",
                                             width="stretch")

    if skip:
        s.qa.append({"round": p["round"], "questions": p["questions"],
                     "answers": [""] * len(p["questions"])})
        send_answers(None)
        st.rerun()
    if submit:
        answers, shown, problems = [], [], []
        for q, f, t in inputs:
            parts = [t.strip()] if t.strip() else []
            if f is not None:
                text, problem = read_answer_file(f)
                if problem:
                    problems.append(problem)
                if text:
                    parts.append(text)
            answer = "\n".join(parts)[:MAX_ANSWER_CHARS]
            shown.append(answer)
            if answer:
                answers.append({"ask": q["ask"], "answer": answer})
        for problem in problems:
            st.warning(f"Could not use {problem}.")
        if not answers:
            st.warning("Nothing to send: type an answer or upload a readable file, or press "
                       "\"I can't answer\".")
            return
        s.qa.append({"round": p["round"], "questions": p["questions"], "answers": shown})
        send_answers(answers)
        st.rerun()


# ---------------------------------------------------------------- result

def result_view(d: dict) -> None:
    s = st.session_state
    if not s.toasted:
        label, _, icon = ui.CATEGORY[d["category"]]
        st.toast(f"{icon} Diagnosis ready: {label}", icon="🩺")
        s.toasted = True
    prelim = preliminary_event()
    run, steps = safe_run(d["run_id"])
    symptom = ((run or {}).get("final_error") or {}).get("step")

    st.markdown(ui.result_banner(d, report.problem_sentence(d["run_id"])), unsafe_allow_html=True)

    left, right = st.columns([3, 1.2], gap="large")
    with left:
        if steps:
            st.markdown(ui.card("🧬 Where it went wrong",
                                ui.step_strip(steps, d["failing_step"], symptom)),
                        unsafe_allow_html=True)
        st.markdown(ui.card("🔎 Evidence used", ui.evidence_list(d["evidence"])),
                    unsafe_allow_html=True)
    with right:
        a, b = st.columns(2)
        if prelim:
            a.markdown(ui.ring(prelim["confidence"], "preliminary (logs)"), unsafe_allow_html=True)
        b.markdown(ui.ring(d["confidence"], "final"), unsafe_allow_html=True)
        chart = ui.confidence_chart(s.events, height=170)
        if chart is not None:
            st.altair_chart(chart, width="stretch")
        if prelim:
            delta = d["confidence"] - prelim["confidence"]
            st.markdown(f"<div class='rd-muted' style='text-align:center'>"
                        f"{'▲' if delta >= 0 else '▼'} {delta:+.2f} from the evidence it gathered"
                        f"<br>{len(screenshots_read())} screenshot(s) read · {len(s.qa)} "
                        f"question round(s)</div>", unsafe_allow_html=True)

    c1, c2, c3 = st.columns(3)
    c1.markdown(ui.card("🛠️ Fix now", f"<div class='rd-action'>{ui.esc(d['fix'])}</div>"),
                unsafe_allow_html=True)
    c2.markdown(ui.card("🧱 Prevention", f"<div class='rd-action'>{ui.esc(d['prevention'])}</div>"),
                unsafe_allow_html=True)
    c3.markdown(ui.card("📝 Start logging", f"<div class='rd-action'>{ui.esc(d['log_gap'])}</div>"),
                unsafe_allow_html=True)
    if d["questions"]:
        st.markdown(ui.card("❓ What would settle it", "".join(
            f"<div class='rd-evi'><span>→</span><span>{ui.esc(q['ask'])}</span></div>"
            for q in d["questions"])), unsafe_allow_html=True)
    export_view(d)


def export_view(d: dict) -> None:
    s = st.session_state
    st.markdown("##### 📤 Share the report")
    if s.exports is None:
        if st.button("✨ Create report (PDF · Markdown · JSON)", type="primary"):
            try:
                s.exports = {k: str(v) for k, v in report.export_all(
                    d, preliminary_event(), s.qa, screenshots_read()).items()}
            except Exception as e:  # disk full, image unreadable...: say so, keep the page
                st.error(f"Could not write the report ({type(e).__name__}: {e}).")
                return
            st.toast("Report saved in exports/", icon="📄")
            st.rerun()
        return
    cols = st.columns(3)
    mime = {"pdf": "application/pdf", "md": "text/markdown", "json": "application/json"}
    label = {"pdf": "📄 PDF (one page)", "md": "📝 Markdown", "json": "🧾 JSON"}
    for col, (kind, path) in zip(cols, s.exports.items()):
        try:
            data = open(path, "rb").read()
        except OSError:
            col.warning(f"{kind}: file missing")
            continue
        col.download_button(label[kind], data, file_name=path.split("/")[-1], mime=mime[kind],
                            key=f"dl_{kind}", width="stretch")
    st.caption("Saved in " + ", ".join(f"`{str(p).replace(str(ROOT) + '/', '')}`"
                                       for p in s.exports.values()))


def details_tabs() -> None:
    s = st.session_state
    tabs = st.tabs(["💬 Conversation", "📜 Timeline", "🧾 Step log", "🖼️ Screenshots",
                    "📊 Trace", "{ } JSON"])
    with tabs[0]:
        if s.qa:
            conversation()
        else:
            st.markdown("<div class='rd-muted'>The agent didn't need to ask you anything.</div>",
                        unsafe_allow_html=True)
    with tabs[1]:
        st.markdown(ui.pipeline(seen_nodes(), "done"), unsafe_allow_html=True)
        st.markdown(feed_html(s.events), unsafe_allow_html=True)
    run, steps = safe_run(s.run_id)
    with tabs[2]:
        if steps:
            st.dataframe([{k: (json.dumps(v) if isinstance(v, dict) else v)
                           for k, v in x.items() if k in ("step", "action", "field", "value",
                                                          "result", "error_code", "message")}
                          for x in steps], hide_index=True, width="stretch")
        if run and run.get("log_problems"):
            st.warning("Log problems: " + "; ".join(run["log_problems"]))
    with tabs[3]:
        read = screenshots_read()
        if not read:
            st.markdown("<div class='rd-muted'>No screenshots were read.</div>",
                        unsafe_allow_html=True)
        try:
            folder = run_folder(s.run_id)
        except ToolError:
            folder = None
        by_step = {x["step"]: x for x in steps}
        for col, n in zip(st.columns(max(len(read), 1)), read):
            shot = by_step.get(n, {}).get("screenshot")
            if folder and shot and (folder / shot).is_file():
                col.image(str(folder / shot), caption=f"step {n}", width="stretch")
    with tabs[4]:
        try:
            trace = json.loads(open(s.trace).read()) if s.trace else None
        except (OSError, json.JSONDecodeError):
            trace = None
        if trace:
            t = trace["totals"]
            m = st.columns(5)
            m[0].metric("Model calls", t["llm_calls"])
            m[1].metric("Tool calls", t["tool_calls"])
            m[2].metric("Tokens" + (" (est.)" if t["tokens_estimated"] else ""),
                        f"{t['input_tokens'] + t['output_tokens']:,}")
            m[3].metric("Time", f"{t['total_latency_s']:.0f} s")
            m[4].metric("Est. cost", f"${t['est_cost_usd']:.3f}")
            st.dataframe(trace["steps"], hide_index=True, width="stretch")
            st.caption(f"`{s.trace.replace(str(ROOT) + '/', '')}`")
    with tabs[5]:
        if s.diagnosis:
            st.json(s.diagnosis)


# ---------------------------------------------------------------- inputs

@st.cache_data(ttl=60)
def sample_runs() -> dict[str, str]:
    """Stored runs, labelled only with what the agent itself may see (never the hidden label)."""
    out = {}
    for d in sorted(RUNS_DIR.glob("RUN-*")):
        try:
            run = json.loads((d / "run.json").read_text())
            err = run.get("final_error") or {}
            shots = len(list((d / "screenshots").glob("*.png")))
            out[d.name] = (f"{d.name} · {run.get('steps_logged', '?')} steps · failed at step "
                           f"{err.get('step')} ({err.get('error_code') or 'no error code'}) · "
                           f"{shots} screenshot{'s' if shots != 1 else ''}")
        except (OSError, json.JSONDecodeError):
            continue
    return out


def _pick_random_sample(run_ids: list[str]) -> None:
    """'Surprise me': choose a different sample run at random (not the one already selected)."""
    others = [r for r in run_ids if r != st.session_state.get("sample")] or run_ids
    st.session_state.sample = random.choice(others)


def input_panel() -> None:
    samples = sample_runs()
    tab_sample, tab_upload = st.tabs(["🧪 Try a sample run", "📤 Diagnose your own files"])
    with tab_sample:
        if not samples:
            st.warning("No sample runs found in data/runs/. Run: python -m generator.generate_runs")
        else:
            if st.session_state.get("sample") not in samples:
                st.session_state.sample = next(iter(samples))
            c1, c2, c3 = st.columns([4, 1, 1], vertical_alignment="bottom")
            run_id = c1.selectbox("Sample run", list(samples), format_func=samples.get,
                                  key="sample",
                                  help="Runs 0018-0021 have thin logs or missing screenshots: "
                                       "the agent will ask you for more evidence.")
            # A callback runs before the next rerun draws the selectbox, so it may set its key.
            c2.button("🎲 Surprise me", width="stretch", on_click=_pick_random_sample,
                      args=(list(samples),))
            if c3.button("🔬 Diagnose", type="primary", width="stretch"):
                st.session_state.adapter_note = None
                start(run_id)
                st.rerun()
            run, steps = safe_run(run_id)
            if run:
                shots = len(list((RUNS_DIR / run_id / "screenshots").glob("*.png")))
                st.markdown(ui.run_preview(run, steps, shots), unsafe_allow_html=True)
    with tab_upload:
        files = st.file_uploader("Step logs (.json .csv .log .txt), screenshots (.png .jpg) or a "
                                 ".zip of a run folder", type=UPLOAD_TYPES,
                                 accept_multiple_files=True,
                                 key=f"uploads_{st.session_state.upload_key}")
        pasted = st.text_area("…or paste log lines", height=110,
                              key=f"pasted_{st.session_state.upload_key}",
                              placeholder="step=6 action=type field=dob value=08/05/1997 "
                                          "result=error error_code=PORTAL_400")
        if st.button("🔬 Diagnose these files", type="primary"):
            if not files and not pasted.strip():
                st.warning("Add at least one file or paste some log lines first.")
                return
            a = adapter.adapt([(f.name, f.getvalue()) for f in files or []], pasted)
            if not a.usable:
                st.error("None of the input could be used: " + "; ".join(a.skipped or ["it was empty"])
                         + ". Accepted: a step log (.json, .csv, .log, .txt), screenshots (.png, "
                           ".jpg) or a .zip of a run folder.")
                return
            try:
                run_id = adapter.save_as_run(a)
            except OSError as e:
                st.error(f"Could not save the upload ({e}). Check that uploads/ is writable.")
                return
            note = f"📥 Adapter: {a.summary()} → saved as **{run_id}**"
            if a.skipped:
                note += "  \n⚠️ Skipped: " + "; ".join(a.skipped)
            st.session_state.adapter_note = note
            start(run_id)
            st.rerun()


# ---------------------------------------------------------------- page

def main() -> None:
    init_state()
    s = st.session_state
    st.markdown(ui.CSS, unsafe_allow_html=True)
    st.markdown(ui.hero(len(sample_runs())), unsafe_allow_html=True)

    busy = s.status in ("running", "waiting")
    if busy or s.status in ("done", "error"):
        c1, c2 = st.columns([5, 1], vertical_alignment="center")
        state = {"running": "🔬 running", "waiting": "💬 waiting for your answer",
                 "done": "✅ done", "error": "⚠️ stopped"}[s.status]
        c1.markdown(f"**Run `{s.run_id}`** · {state}")
        if c2.button("➕ New investigation", disabled=s.status == "running",
                     width="stretch"):
            reset()
            st.rerun()
        if s.adapter_note:
            st.caption(s.adapter_note)
    if not busy:
        if s.status == "idle":
            input_panel()
            st.markdown("<div class='rd-muted' style='margin-top:10px'>💡 Tip: pick a sample to "
                        "see its step log, then press <b>Diagnose</b> and watch the agent work. "
                        "RUN-0019 shows it asking you for help.</div>", unsafe_allow_html=True)
            return
        with st.expander("🔁 Diagnose another run", expanded=False):
            input_panel()

    if s.status == "running":
        follow_running()  # ends with a rerun
    elif s.status == "waiting":
        waiting_view()
    elif s.status == "error":
        st.error(f"**The diagnosis could not finish.** {s.error}")
        if s.trace:
            st.caption(f"Trace saved: `{s.trace.replace(str(ROOT) + '/', '')}`")
        st.caption("Fix the cause above, then press **New investigation** and try again.")
    elif s.status == "done":
        result_view(s.diagnosis)
    if s.events and s.status in ("done", "error"):
        st.markdown("##### 🗂️ Details")
        details_tabs()


try:
    main()
except Exception as e:  # never show a Python traceback on the page
    st.error(f"Something went wrong on this page ({type(e).__name__}: {e}). Press "
             "**New investigation** to start again.")
