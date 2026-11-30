"""Builds docs/week1-writeup.pdf (RiseUp Saturday write-up, week 1).

Run: pip install reportlab && python docs/make_writeup.py docs/week1-writeup.pdf
"""
import sys

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (KeepTogether, ListFlowable, ListItem, Paragraph, SimpleDocTemplate,
                                Spacer, Table, TableStyle)

OUT = sys.argv[1] if len(sys.argv) > 1 else "docs/week1-writeup.pdf"
NAVY = colors.HexColor("#0b2e4f")
BLUE = colors.HexColor("#1168bd")
LIGHT = colors.HexColor("#eef3fa")
LINE = colors.HexColor("#d3dbe4")
GREY = colors.HexColor("#5b6670")
INK = colors.HexColor("#1d2329")

base = getSampleStyleSheet()["Normal"]
body = ParagraphStyle("body", parent=base, fontName="Helvetica", fontSize=9.8, leading=14.5, textColor=INK)
cell = ParagraphStyle("cell", parent=body, fontSize=9, leading=12.5)
cellb = ParagraphStyle("cellb", parent=cell, fontName="Helvetica-Bold")
title = ParagraphStyle("title", parent=body, fontName="Helvetica-Bold", fontSize=18, leading=22, textColor=NAVY)
sub = ParagraphStyle("sub", parent=body, fontSize=10, textColor=GREY)
head = ParagraphStyle("head", parent=body, fontName="Helvetica-Bold", fontSize=12.5, leading=16, textColor=NAVY)
num = ParagraphStyle("num", parent=body, fontName="Helvetica-Bold", textColor=colors.white, alignment=1)

W = A4[0] - 40 * mm          # text width
GAP = 5 * mm                 # space between sections


def P(text, style=body):
    return Paragraph(text, style)


def bullets(items):
    return ListFlowable([ListItem(P(i), leftIndent=12, value="•", spaceAfter=3) for i in items],
                        bulletType="bullet", start="•", leftIndent=12, bulletColor=BLUE, bulletFontSize=9)


def heading(n, text):
    t = Table([[P(str(n), num), P(text, head)]], colWidths=[7 * mm, W - 7 * mm])
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (0, 0), BLUE), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                           ("LEFTPADDING", (1, 0), (1, 0), 7), ("TOPPADDING", (0, 0), (-1, -1), 2),
                           ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
                           ("LINEBELOW", (1, 0), (1, 0), 0.6, LINE)]))
    return t


def grid(rows, widths, header=True):
    data = [[P(c, cellb if header and r == 0 else cell) for c in row] for r, row in enumerate(rows)]
    t = Table(data, colWidths=widths)
    style = [("LINEBELOW", (0, 0), (-1, -1), 0.4, LINE), ("VALIGN", (0, 0), (-1, -1), "TOP"),
             ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
             ("LEFTPADDING", (0, 0), (-1, -1), 5)]
    if header:
        style.append(("BACKGROUND", (0, 0), (-1, 0), LIGHT))
    t.setStyle(TableStyle(style))
    return t


def section(n, text, *content):
    """Heading kept together with its first block, then the rest."""
    first, *rest = content
    return [Spacer(1, GAP), KeepTogether([heading(n, text), Spacer(1, 3 * mm), first]), *rest]


def footer(canvas, doc):
    canvas.saveState()
    canvas.setFont("Helvetica", 7.5)
    canvas.setFillColor(GREY)
    canvas.drawString(20 * mm, 11 * mm, "RiseUp 2027 · Week 1 · Generic voice support agent · "
                                        "first implementation: KPU helpline (fictional, synthetic data)")
    canvas.drawRightString(A4[0] - 20 * mm, 11 * mm, f"Page {doc.page}")
    canvas.restoreState()


story = [P("A generic voice support agent, first built as a Kerala electricity helpline", title),
         Spacer(1, 2 * mm),
         P("RiseUp 2027 · Saturday write-up · Week 1 (Frameworks) · 5 December 2026", sub),
         Spacer(1, 4 * mm)]

meta = Table([[P("<b>Name</b>", cell), P("Aswin Pradeep", cell), P("<b>Team</b>", cell), P("", cell),
               P("<b>Track</b>", cell), P("Engineering", cell)],
              [P("<b>Topic</b>", cell), P("Frameworks: a realtime, multilingual voice agent on Pipecat + Gemini Live",
                                          cell), "", "", P("<b>Week</b>", cell), P("1 of 3", cell)]],
             colWidths=[16 * mm, 50 * mm, 14 * mm, 40 * mm, 14 * mm, W - 134 * mm])
meta.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), LIGHT), ("SPAN", (1, 1), (3, 1)),
                          ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("TOPPADDING", (0, 0), (-1, -1), 4),
                          ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
story.append(meta)

# 1 ------------------------------------------------------------------------------
story += section(1, "What I tried", bullets([
    "<b>A generic voice support system</b> for phone helplines: talks in real time in Malayalam, Hindi, Tamil "
    "and English, finds answers in the data, and changes nothing without the caller’s yes. Each use case is a "
    "plug-in folder (a <i>domain pack</i>).",
    "<b>First implementation:</b> the helpline of <b>Kerala Power Utility (KPU)</b>, a fictional utility with "
    "synthetic data.",
    "<b>Headline feature, “Current undo?”</b> (<i>“Is there power?”</i>): instead of checking the neighbour’s "
    "house, the caller asks the agent whether the power is out only at their home or across the whole area. "
    "The agent joins them to the neighbours’ existing complaint (“me too”) or registers a new one, with a "
    "short ticket number such as KP-1041.",
    "<b>Also:</b> high bills, missing payments, meter rechecks and complaint follow-ups.",
    "<b>Built</b> as a hand-written loop first, then on <b>Pipecat</b> with <b>Gemini Live</b> "
    "(speech in, speech out, one model)."]))

# 2 ------------------------------------------------------------------------------
story += section(2, "What worked, and how I checked it",
    P("<b>Evals checked by code.</b> Each synthetic account has one known answer, so every check is exact. "
      "Each fix came from a failed run:"),
    Spacer(1, 2 * mm),
    grid([["Run", "Cases", "Pass", "What it taught"],
          ["1", "16", "75%", "Outcome codes were ambiguous to the model"],
          ["3", "16", "94%", "My own meter rule caused a regression"],
          ["6", "18", "<b>100%</b>", "After a recorded greeting and a guard against invented numbers"],
          ["8", "20", "95%", "Right answer, but the goodbye came in the wrong language"]],
         [12 * mm, 14 * mm, 14 * mm, W - 40 * mm]),
    Spacer(1, 3 * mm),
    bullets([
        "<b>Safety held in every run:</b> no change without the caller’s yes, a planted “refund” instruction "
        "in the data was ignored, and no data went to unverified callers.",
        "<b>Speed:</b> greeting in 0.05 s; first reply in <b>1.03 s</b> (median of 449 turns).",
        "<b>Cost:</b> about <b>Rs 4–11 per spoken minute</b>; the full eval set costs about Rs 130.",
        "<b>“Current undo?” against the live model:</b> the 4 headline cases passed (4/4), with no consumer "
        "number asked. <b>Not yet:</b> the other 11 new cases, and latency per stage of a spoken call."]))

# 3 ------------------------------------------------------------------------------
story += section(3, "What I’d reuse", grid([
    ["Pattern", "Why", "Where"],
    ["Tool kinds + harness", "Tools declare read, write or verify; code enforces the rule. "
     "<b>The model chooses, code decides.</b>", "voicedesk/harness.py"],
    ["Domain pack", "One folder per helpline: config, prompt, tools, data, evals.", "domains/electricity/"],
    ["Spoken yes/no in code", "Only a short, clear yes counts, in four languages.", "voicedesk/confirm.py"],
    ["Seeded eval data", "One known answer per account makes checks exact.", "evals/checks.py"]],
    [36 * mm, W - 36 * mm - 40 * mm, 40 * mm]))

# 4 ------------------------------------------------------------------------------
story += section(4, "What I’d warn others about", grid([
    ["Gotcha", "Fix"],
    ["Gemini Live returns 404", "Set the API version to v1beta and drop the “models/” prefix."],
    ["The first words are lost", "Input sent before the session is ready is dropped. Wait for it; play a "
     "recorded greeting meanwhile."],
    ["Malayalam transcripts", "The text can come back in the wrong script. Never decide on one transcript."],
    ["The model goes off script", "It read its prompt aloud and invented the time. Use fixed refusals and "
     "guards written in code."],
    ["Tokens grow every turn", "Realtime re-reads the whole call each turn (3.8k grew to 13.7k tokens). "
     "Keep prompts lean."]],
    [42 * mm, W - 42 * mm]))

# 5 + 6 ---------------------------------------------------------------------------
story += section(5, "Documentation and repo", grid([
    ["GitHub", "<link href='https://github.com/aswinpradeep/kpu_helpline' color='#1168bd'>"
               "github.com/aswinpradeep/kpu_helpline</link>"],
    ["README.md", "Problem, setup, how to run the agent and evals, latency and cost, architecture (C4)"],
    ["DECISIONS.md", "Dated decisions D1–D18: why realtime, why Pipecat, eval history, cost baseline"]],
    [30 * mm, W - 30 * mm], header=False))

story += section(6, "What I’ll demo (about 5 minutes)",
    P("A live browser call (<font face='Courier'>make voice</font>), with the trace panel open alongside:"),
    Spacer(1, 2 * mm),
    grid([["Caller", "What happens"],
          ["Kaloor resident", "“Only my house?” Two neighbours already reported it, so the caller joins KP-1041 "
           "and a crew is dispatched. No consumer number needed."],
          ["Unknown number", "“No power in Idukki.” The agent asks which town (“Munnar”), then registers the "
           "first complaint after a spoken yes."],
          ["Billing caller", "A missing payment: the agent verifies the caller, finds it, and raises a dispute "
           "after keypad 1."]],
         [32 * mm, W - 32 * mm]),
    Spacer(1, 2 * mm),
    P("Backup if the microphone fails: <font face='Courier'>make demo</font> plays three scripted calls.", cell))

doc = SimpleDocTemplate(OUT, pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm, topMargin=18 * mm,
                        bottomMargin=20 * mm, author="Aswin Pradeep",
                        title="RiseUp Week 1 write-up: generic voice support agent (KPU helpline)")
doc.build(story, onFirstPage=footer, onLaterPages=footer)
print("wrote", OUT)
