"""Look and feel of the RunDoctor UI: one CSS block and small HTML building blocks.

Everything that comes from the model, a log or OCR is passed through esc() before it goes into
HTML, so text inside a run (even injected instructions) can never break or restyle the page.
"""

from html import escape

import altair as alt

CATEGORY = {  # label, colour, icon
    "OCR_MISREAD": ("OCR misread", "#F59E0B", "🔍"),
    "DATE_FORMAT": ("Date-format mismatch", "#22D3EE", "📅"),
    "POPUP_BLOCKED": ("Pop-up blocked a step", "#F472B6", "🪟"),
    "INSUFFICIENT_EVIDENCE": ("Insufficient evidence", "#94A3B8", "❔"),
}
STAGES = [("adapt_input", "Adapt input", "📥"), ("profile", "Profile", "🧾"),
          ("investigate", "Investigate", "🕵️"), ("diagnose", "Diagnose", "🩺"),
          ("retrieve_evidence", "Retrieve evidence", "🖼️"), ("ask_operator", "Ask operator", "💬"),
          ("rediagnose", "Re-diagnose", "🔁"), ("output", "Output", "✅")]
STAGE_NAME = {k: n for k, n, _ in STAGES}
STEP_LABEL = {"load_referral": "load doc", "ocr_read": "OCR read", "open_portal": "open portal",
              "submit": "submit", "wait_for_element": "wait", "scroll": "scroll"}


def esc(text) -> str:
    return escape(str(text if text is not None else ""))


def conf_color(c: float) -> str:
    return "#34D399" if c >= 0.8 else "#FBBF24" if c >= 0.5 else "#F87171"


CSS = """
<style>
.block-container {padding-top: 3rem; max-width: 1250px;}
.rd-hero {padding: 22px 26px; border-radius: 18px; margin-bottom: 14px;
  background: radial-gradient(1200px 200px at 0% 0%, rgba(139,92,246,.35), transparent),
              radial-gradient(800px 200px at 100% 0%, rgba(34,211,238,.22), transparent), #121829;
  border: 1px solid rgba(139,92,246,.35);}
.rd-title {font-size: 2.3rem; font-weight: 800; letter-spacing: -.5px; margin: 0;
  background: linear-gradient(90deg,#C4B5FD,#67E8F9 60%,#F9A8D4); -webkit-background-clip: text;
  -webkit-text-fill-color: transparent;}
.rd-sub {color: #A5B0CC; margin-top: 2px;}
.rd-chips {margin-top: 12px; display: flex; gap: 8px; flex-wrap: wrap;}
.rd-chip {font-size: .78rem; padding: 4px 10px; border-radius: 999px; background: rgba(255,255,255,.06);
  border: 1px solid rgba(255,255,255,.10); color: #CBD5E1;}

.rd-card {background: #141A2B; border: 1px solid rgba(255,255,255,.08); border-radius: 14px;
  padding: 16px 18px; margin-bottom: 12px;}
.rd-card h4 {margin: 0 0 8px 0; font-size: .95rem; color: #C4B5FD; letter-spacing: .3px;}
.rd-muted {color: #94A3B8; font-size: .85rem;}

/* pipeline */
.rd-pipe {display: flex; align-items: center; flex-wrap: wrap; gap: 6px; margin: 6px 0 12px 0;}
.rd-stage {display: flex; align-items: center; gap: 6px; padding: 6px 12px; border-radius: 999px;
  font-size: .82rem; border: 1px solid rgba(255,255,255,.10); color: #64748B; background: #0F1424;}
.rd-stage.done {color: #A7F3D0; border-color: rgba(52,211,153,.45); background: rgba(52,211,153,.08);}
.rd-stage.active {color: #fff; border-color: #8B5CF6; background: rgba(139,92,246,.25);
  animation: rdpulse 1.2s ease-in-out infinite;}
.rd-stage.paused {color: #FDE68A; border-color: #F59E0B; background: rgba(245,158,11,.15);}
.rd-arrow {color: #334155;}
@keyframes rdpulse {0%,100% {box-shadow: 0 0 0 0 rgba(139,92,246,.55);}
  50% {box-shadow: 0 0 0 7px rgba(139,92,246,0);}}

/* event feed */
.rd-ev {display: flex; gap: 10px; padding: 8px 10px; border-radius: 10px; margin-bottom: 6px;
  background: #10162A; border-left: 3px solid #334155; font-size: .88rem;}
.rd-ev .t {color: #64748B; font-family: ui-monospace, monospace; min-width: 48px;}
.rd-ev.llm {border-left-color: #8B5CF6;} .rd-ev.tool {border-left-color: #22D3EE;}
.rd-ev.diag {border-left-color: #34D399; background: #0F1D22;}
.rd-ev.guard, .rd-ev.retry {border-left-color: #F59E0B;} .rd-ev.node {border-left-color: transparent;
  background: transparent; color: #C4B5FD; font-weight: 700; padding: 4px 10px;}
.rd-ev code {background: rgba(34,211,238,.10); color: #67E8F9; padding: 1px 6px; border-radius: 6px;}
.rd-why {color: #CBD5E1; font-style: italic;}

/* hypothesis bars */
.rd-hyp {margin: 4px 0 2px 58px;} .rd-hyp.flat {margin: 6px 0;}
.rd-bar {height: 8px; border-radius: 6px; background: #1E293B; overflow: hidden; margin-top: 3px;}
.rd-bar > div {height: 100%; border-radius: 6px;}
.rd-hyp-label {font-size: .8rem; color: #A5B0CC;}

/* result */
.rd-result {padding: 20px 22px; border-radius: 18px; margin: 6px 0 14px 0;
  background: linear-gradient(135deg, rgba(var(--c),.18), rgba(20,26,43,1) 55%);
  border: 1px solid rgba(var(--c),.55);}
.rd-badge {display: inline-block; padding: 5px 12px; border-radius: 999px; font-weight: 700;
  font-size: .85rem; color: #0B0F1A;}
.rd-stagebadge {display: inline-block; margin-left: 8px; padding: 4px 10px; border-radius: 999px;
  font-size: .78rem; border: 1px solid rgba(255,255,255,.2); color: #E5E7EF;}
.rd-cause {font-size: 1.25rem; font-weight: 600; margin: 12px 0 6px 0; line-height: 1.45;}
.rd-problem {color: #A5B0CC; font-size: .92rem;}
.rd-ring {width: 112px; height: 112px; border-radius: 50%; display: grid; place-items: center;
  margin: auto;}
.rd-ring > div {width: 86px; height: 86px; border-radius: 50%; background: #141A2B;
  display: grid; place-items: center; font-size: 1.5rem; font-weight: 800;}
.rd-ring-label {text-align: center; color: #94A3B8; font-size: .78rem; margin-top: 6px;}

/* step strip */
.rd-steps {display: flex; flex-wrap: wrap; gap: 6px; margin-top: 6px;}
.rd-step {padding: 6px 9px; border-radius: 10px; font-size: .74rem; background: #10162A;
  border: 1px solid rgba(255,255,255,.08); color: #94A3B8; min-width: 54px; text-align: center;}
.rd-step b {display: block; color: #E5E7EF; font-size: .85rem;}
.rd-step.ok b {color: #6EE7B7;} .rd-step.err {border-color: #F87171; background: rgba(248,113,113,.10);}
.rd-step.err b {color: #FCA5A5;}
.rd-step.root {border: 2px solid #FBBF24; background: rgba(251,191,36,.14);
  box-shadow: 0 0 14px rgba(251,191,36,.35);}
.rd-step.root b {color: #FDE68A;}
.rd-legend {font-size: .75rem; color: #94A3B8; margin-top: 8px;}

.rd-evi {display: flex; gap: 8px; margin: 6px 0; font-size: .9rem;}
.rd-evi span:first-child {color: #34D399;}
.rd-action {font-size: .92rem; line-height: 1.5;}
</style>
"""


def hero(n_samples: int) -> str:
    chips = ["🛡️ Read-only", "🔒 Local OCR (Tesseract)", "🧪 Synthetic data only",
             f"📂 {n_samples} sample runs", "🧭 LangGraph agent"]
    return (f"<div class='rd-hero'><div class='rd-title'>🩺 RunDoctor</div>"
            f"<div class='rd-sub'>Finds why a bot run failed, from whatever logs exist: logs first, "
            f"then the stored screenshot, then you, until the cause is confirmed or honestly "
            f"unknown.</div><div class='rd-chips'>"
            + "".join(f"<span class='rd-chip'>{c}</span>" for c in chips) + "</div></div>")


def pipeline(seen: list[str], status: str) -> str:
    current = seen[-1] if seen else None
    parts = []
    for key, name, icon in STAGES:
        cls = ""
        if key == current and status == "running":
            cls = "active"
        elif key == current and status == "waiting":
            cls = "paused"
        elif key in seen:
            cls = "done"
        parts.append(f"<span class='rd-stage {cls}'>{icon} {name}</span>")
    return "<div class='rd-pipe'>" + "<span class='rd-arrow'>›</span>".join(parts) + "</div>"


def hyp_bars(hypotheses: list[dict], flat: bool = False) -> str:
    """Hypotheses as coloured bars (indented under a feed item, or flat inside a card)."""
    out = []
    for h in sorted(hypotheses, key=lambda h: -h["confidence"])[:4]:
        c = h["confidence"]
        out.append(f"<div class='rd-hyp{' flat' if flat else ''}'><span class='rd-hyp-label'>{c:.2f} · {esc(h['cause'])[:110]}"
                   f"</span><div class='rd-bar'><div style='width:{c * 100:.0f}%;"
                   f"background:{conf_color(c)}'></div></div></div>")
    return "".join(out)


def event_html(e: dict) -> str:
    """One trace event as a feed item (or '' for events not worth showing)."""
    kind, t = e["type"], f"<span class='t'>{e['t']:.1f}s</span>"
    if kind == "node":
        icon = next((i for k, _, i in STAGES if k == e["node"]), "•")
        return f"<div class='rd-ev node'>{icon} {esc(STAGE_NAME.get(e['node'], e['node']))}</div>"
    if kind == "adapter":
        return f"<div class='rd-ev'>{t}<span>📥 Found {esc(e['summary'])}</span></div>"
    if kind == "llm_call":
        why = e.get("reason") or e.get("parse_error") or ""
        return (f"<div class='rd-ev llm'>{t}<span>🧠 <span class='rd-why'>{esc(why)}</span>"
                f"<br><span class='rd-muted'>model call · {e['latency_s']} s · "
                f"{e['input_tokens'] + e['output_tokens']:,} tokens</span></span></div>")
    if kind == "tool_call":
        args = ", ".join(esc(v) for v in e["args"].values())
        return (f"<div class='rd-ev tool'>{t}<span>🔧 <code>{esc(e['tool'])}({args})</code> "
                f"<span class='rd-muted'>{e['latency_s']} s</span><br>{esc(e.get('brief', ''))}"
                f"</span></div>")
    if kind == "diagnosis":
        label, color, icon = CATEGORY[e["category"]]
        step = e["failing_step"] if e["failing_step"] is not None else "?"
        return (f"<div class='rd-ev diag'>{t}<span>{icon} <b style='color:{color}'>{label}</b> "
                f"at step {esc(step)} · confidence <b style='color:{conf_color(e['confidence'])}'>"
                f"{e['confidence']:.2f}</b></span></div>" + hyp_bars(e["hypotheses"]))
    if kind == "guard":
        detail = e.get("reason") or e.get("call") or e.get("confidence") or ""
        return f"<div class='rd-ev guard'>{t}<span>🛡️ Guard <b>{esc(e['guard'])}</b> {esc(detail)}</span></div>"
    if kind == "retry":
        return (f"<div class='rd-ev retry'>{t}<span>🔁 Retry {esc(e['target'])} (attempt "
                f"{e['attempt']}): {esc(e['error'][:80])}; waiting {e['wait_s']} s</span></div>")
    if kind == "questions" and "answers" in e:
        what = (f"answered {len(e['answers'])} question(s)" if e.get("answered")
                else "skipped: finish with the best answer")
        return f"<div class='rd-ev'>{t}<span>💬 Operator {what}</span></div>"
    return ""


def confidence_chart(events: list[dict], height: int = 210):
    """Confidence after each diagnosis, with the 0.80 'answer' bar and 0.50 'abstain' bar."""
    rows = []
    for i, e in enumerate(x for x in events if x["type"] == "diagnosis"):
        name = "Preliminary" if e["node"] == "diagnose" and i == 0 else f"Re-diagnosis {i}"
        rows.append({"n": i + 1, "label": name, "confidence": e["confidence"],
                     "category": CATEGORY[e["category"]][0]})
    if not rows:
        return None
    base = alt.Chart(alt.Data(values=rows)).encode(
        x=alt.X("n:O", title=None, axis=alt.Axis(labelExpr="'#' + datum.value", labelAngle=0)),
        y=alt.Y("confidence:Q", scale=alt.Scale(domain=[0, 1]), title="confidence"))
    line = base.mark_line(color="#8B5CF6", strokeWidth=3)
    points = base.mark_circle(size=140, color="#C4B5FD").encode(
        tooltip=[alt.Tooltip("label:N"), alt.Tooltip("category:N"),
                 alt.Tooltip("confidence:Q", format=".2f")])
    rules = alt.Chart(alt.Data(values=[{"y": 0.8, "t": "answer ≥ 0.80"},
                                       {"y": 0.5, "t": "abstain < 0.50"}])).mark_rule(
        strokeDash=[5, 4], color="#64748B").encode(y="y:Q")
    text = alt.Chart(alt.Data(values=[{"y": 0.8, "t": "answer ≥ 0.80"},
                                      {"y": 0.5, "t": "abstain < 0.50"}])).mark_text(
        align="left", dx=4, dy=-6, color="#94A3B8", fontSize=11).encode(
        y="y:Q", x=alt.value(0), text="t:N")
    return (rules + text + line + points).properties(height=height).configure_view(
        strokeWidth=0).configure(background="transparent").configure_axis(
        labelColor="#94A3B8", titleColor="#94A3B8", gridColor="#1E293B", domainColor="#334155")


def ring(value: float, label: str, color: str | None = None) -> str:
    color = color or conf_color(value)
    return (f"<div class='rd-ring' style='background:conic-gradient({color} {value * 360:.0f}deg,"
            f" #1E293B 0deg)'><div style='color:{color}'>{value:.2f}</div></div>"
            f"<div class='rd-ring-label'>{esc(label)}</div>")


def result_banner(d: dict, problem: str) -> str:
    label, color, icon = CATEGORY[d["category"]]
    rgb = ",".join(str(int(color[i:i + 2], 16)) for i in (1, 3, 5))
    step = f"step {d['failing_step']}" if d["failing_step"] is not None else "step unknown"
    stage = "✔ Confirmed with evidence" if d["stage"] == "confirmed" else "◌ Preliminary (logs only)"
    if d["category"] == "INSUFFICIENT_EVIDENCE":
        stage = "Honest answer: the evidence can't tell yet"
    return (f"<div class='rd-result' style='--c:{rgb}'>"
            f"<span class='rd-badge' style='background:{color}'>{icon} {label} · {step}</span>"
            f"<span class='rd-stagebadge'>{esc(stage)}</span>"
            f"<div class='rd-cause'>{esc(d['root_cause'])}</div>"
            f"<div class='rd-problem'>Problem reported by the run: {esc(problem)}</div></div>")


def step_strip(steps: list[dict], failing_step, symptom_step) -> str:
    """Every logged step as a chip: green ok, red error, amber glow where the problem started."""
    chips = []
    for s in steps:
        n = s["step"]
        cls = "err" if s.get("result") == "error" else "ok" if s.get("result") == "ok" else ""
        if n == failing_step:
            cls += " root"
        what = STEP_LABEL.get(s.get("action"), s.get("field") or s.get("action") or "")
        if s.get("action") == "type":
            what = s.get("field") or "type"
        title = esc(f"step {n}: {s.get('action')} {s.get('field') or ''} = {s.get('value')}")
        chips.append(f"<div class='rd-step {cls}' title='{title}'><b>{n}</b>{esc(str(what)[:11])}</div>")
    legend = ("<div class='rd-legend'>🟩 ok &nbsp; 🟥 where the error appeared &nbsp; 🟨 where the "
              "problem started (the failing step). Hover a step for its log line.</div>")
    return "<div class='rd-steps'>" + "".join(chips) + "</div>" + legend


def card(title: str, body_html: str) -> str:
    return f"<div class='rd-card'><h4>{title}</h4>{body_html}</div>"


def evidence_list(items: list[str]) -> str:
    return "".join(f"<div class='rd-evi'><span>✔</span><span>{esc(i)}</span></div>" for i in items) \
        or "<div class='rd-muted'>No evidence listed.</div>"


def run_preview(meta: dict, steps: list[dict], shots: int) -> str:
    err = meta.get("final_error") or {}
    return card("Run preview", f"<div class='rd-muted'>{len(steps)} steps logged · failed at step "
                f"{esc(err.get('step'))} · {esc(err.get('error_code') or 'no error code')} · "
                f"{shots} screenshot{'s' if shots != 1 else ''} stored</div>"
                + step_strip(steps, None, None).split("<div class='rd-legend'>")[0]
                + f"<div class='rd-muted' style='margin-top:8px'>Error: "
                  f"{esc(err.get('message') or 'none logged')}</div>")
