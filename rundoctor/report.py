"""Failure report export: PDF (one page, ReportLab), Markdown and JSON. Saved in exports/.

The report is built from the validated Diagnosis plus what the investigation recorded:
the preliminary (logs-only) diagnosis, the operator Q&A and the key screenshot. Nothing here
calls the model; it only formats what the agent already concluded.
"""

import json
import re
from datetime import datetime
from pathlib import Path

from .config import ROOT
from .tools import ToolError, load_run, run_folder

EXPORTS_DIR = ROOT / "exports"
CATEGORY_TEXT = {
    "OCR_MISREAD": "OCR misread",
    "DATE_FORMAT": "Date-format mismatch",
    "POPUP_BLOCKED": "Pop-up blocked a step",
    "INSUFFICIENT_EVIDENCE": "Insufficient evidence",
}


def problem_sentence(run_id: str) -> str:
    """What went wrong, as the run itself reports it (one sentence)."""
    try:
        run, _ = load_run(run_id)
    except ToolError as e:
        return f"Run {run_id}: {e.message}"
    err = run.get("final_error") or {}
    if not err.get("step"):
        return f"Run {run_id} failed; its log doesn't say where."
    what = err.get("message") or err.get("error_code") or "no error message was logged"
    return f"Run {run_id} failed at step {err['step']}: {what}"


def key_screenshot(run_id: str, diagnosis: dict, steps_read: list[int]) -> Path | None:
    """The screenshot that best supports the answer: the failing step's if it was read,
    otherwise the first one the agent read. None if it read none."""
    if not steps_read:
        return None
    try:
        folder = run_folder(run_id)
        _, steps = load_run(run_id)
    except ToolError:
        return None
    by_step = {s["step"]: s.get("screenshot") for s in steps}
    order = ([diagnosis["failing_step"]] if diagnosis.get("failing_step") in steps_read else []) \
        + list(steps_read)
    for n in order:
        shot = by_step.get(n)
        if shot and ".." not in shot and (folder / shot).is_file():
            return folder / shot
    return None


def _report(diagnosis: dict, preliminary: dict | None, qa: list[dict]) -> dict:
    d = diagnosis
    step = d["failing_step"] if d["failing_step"] is not None else "unknown"
    return {
        "title": f"RunDoctor failure report: {d['run_id']}",
        "date": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "problem": problem_sentence(d["run_id"]),
        "cause_title": f"{CATEGORY_TEXT[d['category']]} (failing step: {step})",
        "stage": "Confirmed (screenshot or operator evidence was used)" if d["stage"] == "confirmed"
                 else "Preliminary (from the logs only)",
        "confidence": (f"{preliminary['confidence']:.2f} preliminary ({preliminary['category']}) "
                       f"→ {d['confidence']:.2f} final" if preliminary
                       else f"{d['confidence']:.2f}"),
        "qa": [(q["ask"], a) for r in qa for q, a in zip(r["questions"], r["answers"]) if a],
    }


def to_markdown(diagnosis: dict, preliminary: dict | None = None, qa: list[dict] = (),
                screenshot: Path | None = None) -> str:
    d, r = diagnosis, _report(diagnosis, preliminary, list(qa))
    lines = [f"# {r['title']}", "", f"*{r['date']} · {r['stage']}*", "",
             f"**Problem:** {r['problem']}", "",
             f"**Root cause: {r['cause_title']}.** {d['root_cause']}", "",
             f"**Confidence:** {r['confidence']}", "", "**Evidence**"]
    lines += [f"- {e}" for e in d["evidence"]] or ["- (none)"]
    if screenshot:
        lines += ["", f"Key screenshot: `{screenshot.relative_to(ROOT)}`"]
    if r["qa"]:
        lines += ["", "**Operator answers**"] + [f"- {q} → {a}" for q, a in r["qa"]]
    lines += ["", f"**Fix now:** {d['fix']}", "", f"**Prevention:** {d['prevention']}", "",
              f"**Start logging:** {d['log_gap']}"]
    if d["questions"]:
        lines += ["", "**Still open**"] + [f"- {q['ask']}" for q in d["questions"]]
    return "\n".join(lines) + "\n"


def to_pdf(path: Path, diagnosis: dict, preliminary: dict | None = None, qa: list[dict] = (),
           screenshot: Path | None = None) -> None:
    """A clean one-page PDF. Long text is shortened so it stays on one page."""
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import Image, KeepInFrame, Paragraph, SimpleDocTemplate, Spacer

    from xml.sax.saxutils import escape

    d, r = diagnosis, _report(diagnosis, preliminary, list(qa))
    ss = getSampleStyleSheet()
    body = ParagraphStyle("b", parent=ss["BodyText"], fontSize=9.5, leading=12.5)
    small = ParagraphStyle("s", parent=body, fontSize=8.5, leading=11, textColor="#444444")
    head = ParagraphStyle("h", parent=ss["Heading3"], fontSize=10.5, spaceBefore=6, spaceAfter=2)

    def para(text, style=body, limit=600):
        text = str(text)
        return Paragraph(escape(text if len(text) <= limit else text[:limit] + "…"), style)

    def section(title, text, limit=600):
        return [Paragraph(escape(title), head), para(text, limit=limit)]

    flow = [Paragraph(escape(r["title"]), ss["Title"]),
            para(f"{r['date']} · {r['stage']} · Confidence {r['confidence']}", small),
            Spacer(1, 4)]
    flow += section("Problem", r["problem"])
    flow += section(f"Root cause: {r['cause_title']}", d["root_cause"])
    flow.append(Paragraph("Evidence", head))
    flow += [para(f"• {e}", limit=260) for e in d["evidence"][:6]]
    if screenshot:
        img = Image(str(screenshot))
        scale = min(110 * mm / img.drawWidth, 70 * mm / img.drawHeight)
        img.drawWidth, img.drawHeight = img.drawWidth * scale, img.drawHeight * scale
        flow += [Spacer(1, 4), img, para(f"Key screenshot: {screenshot.name}", small)]
    if r["qa"]:
        flow.append(Paragraph("Operator answers", head))
        flow += [para(f"• {q} → {a}", limit=260) for q, a in r["qa"][:4]]
    flow += section("Fix now", d["fix"], 400)
    flow += section("Prevention", d["prevention"], 400)
    flow += section("Start logging", d["log_gap"], 300)
    flow += [Spacer(1, 6), para("Generated by RunDoctor (read-only diagnosis). Synthetic data.", small)]

    doc = SimpleDocTemplate(str(path), pagesize=A4, leftMargin=16 * mm, rightMargin=16 * mm,
                            topMargin=14 * mm, bottomMargin=14 * mm,
                            title=r["title"], author="RunDoctor")
    # KeepInFrame shrinks the content if needed, so the report is always one page.
    doc.build([KeepInFrame(doc.width, doc.height, flow, mode="shrink")])


def export_all(diagnosis: dict, preliminary: dict | None = None, qa: list[dict] = (),
               steps_read: list[int] = ()) -> dict[str, Path]:
    """Write the PDF, Markdown and JSON reports to exports/ and return their paths."""
    EXPORTS_DIR.mkdir(exist_ok=True)
    safe = re.sub(r"[^A-Za-z0-9_-]", "_", diagnosis["run_id"])[:40]
    base = EXPORTS_DIR / f"{safe}_{datetime.now():%Y%m%dT%H%M%S}"
    shot = key_screenshot(diagnosis["run_id"], diagnosis, list(steps_read))
    paths = {"pdf": base.with_suffix(".pdf"), "md": base.with_suffix(".md"),
             "json": base.with_suffix(".json")}
    to_pdf(paths["pdf"], diagnosis, preliminary, qa, shot)
    paths["md"].write_text(to_markdown(diagnosis, preliminary, qa, shot))
    paths["json"].write_text(json.dumps(diagnosis, indent=2))
    return paths
