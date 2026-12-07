"""Make a sample PDF for Luna's PDF import from a scene JSON file.

Page 1 is a plan drawing (top view) for people. A drawing's lines carry no heights, so page 2 onwards
holds what Luna reads: the meta lines (Title:, Description:, Void:, Clearance:, Clearance rule:) and
the element schedule, a ruled table whose header row uses exactly the CSV column names.

    uv run python scripts/make_sample_pdf.py scenes/S08.json samples/office-void-drawing.pdf --title "..."
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from fpdf import FPDF
from fpdf.fonts import FontFace

from luna.geometry import detect
from luna.scene import Element, Scene, scene_from_dict

COLUMNS = ["id", "name", "system", "kind", "axis", "min_x", "min_y", "min_z", "max_x", "max_y", "max_z",
           "can_resize", "movable", "opening_max_mm", "opening_zone_start", "opening_zone_end"]
NUMERIC = {"min_x", "min_y", "min_z", "max_x", "max_y", "max_z", "opening_max_mm", "opening_zone_start",
           "opening_zone_end"}

SYSTEMS = [  # (system, legend label, colour)
    ("structure", "Structure", (128, 128, 128)),
    ("hvac", "HVAC", (31, 119, 214)),
    ("plumbing", "Plumbing", (0, 150, 136)),
    ("drainage", "Drainage", (141, 94, 52)),
    ("fire", "Fire", (204, 45, 62)),
    ("electrical", "Electrical", (240, 165, 0)),
]
COLOUR = {s: c for s, _, c in SYSTEMS}
CLASH = (230, 0, 0)
INK = (35, 35, 35)
MUTED = (110, 110, 110)
GRID = (222, 226, 232)

PAGE_W, PAGE_H = 297.0, 210.0
FRAME = 10.0                      # drawing frame inset from the page edge
SIDE_X = 213.0                    # left edge of the legend / title block column on page 1
PLAN = (24.0, 27.0, 207.0, 186.0)  # plan area on page 1: x0, y0, x1, y1 (mm on paper)
SCALES = [10, 20, 25, 50, 75, 100, 125, 150, 200, 250, 500, 1000, 2000, 5000, 10000]
GRID_STEPS = [250, 500, 1000, 2000, 2500, 5000, 10000, 20000, 50000]
FIXED_DATE = datetime(2026, 1, 1, tzinfo=timezone.utc)  # stable bytes from run to run; no date is printed

_PLAIN = str.maketrans({"—": "-", "–": "-", "−": "-", "‘": "'", "’": "'",
                        "“": '"', "”": '"', "…": "...", "≤": "<=", "≥": ">=",
                        "→": "->", " ": " "})


def plain(text) -> str:
    """Text the built-in PDF fonts can show (Latin-1)."""
    return str(text).translate(_PLAIN).encode("latin-1", "replace").decode("latin-1")


def tint(rgb: tuple[int, int, int], k: float) -> tuple[int, int, int]:
    """Mix a colour with white (k > 0) or black (k < 0)."""
    if k >= 0:
        return tuple(round(c + (255 - c) * k) for c in rgb)
    return tuple(round(c * (1 + k)) for c in rgb)


def schedule_row(e: Element) -> list[str]:
    lo, hi = e.box.min, e.box.max
    op = e.openings
    return [e.id, plain(e.name), e.system, e.kind, e.axis, *(str(v) for v in lo), *(str(v) for v in hi),
            "yes" if e.can_resize else "no", "yes" if e.movable else "no",
            str(op.max_size_mm) if op else "", str(op.zone[0]) if op else "", str(op.zone[1]) if op else ""]


def clearance_rule_text(scene: Scene) -> str:
    return "; ".join(f"{k}={v}" for k, v in sorted(scene.clearance_rules.items()))


class SheetPDF(FPDF):
    def __init__(self, title: str):
        super().__init__(orientation="L", unit="mm", format="A4")
        self.sheet_title = title
        self.set_creation_date(FIXED_DATE)
        self.set_title(plain(title))
        self.set_author("Luna (synthetic sample)")
        self.set_creator("scripts/make_sample_pdf.py")
        self.set_margins(FRAME + 4, FRAME + 4, FRAME + 4)
        self.set_auto_page_break(auto=True, margin=16)

    def footer(self):
        self.set_xy(FRAME, PAGE_H - 9)
        self.set_font("Helvetica", "", 6.5)
        self.set_text_color(*MUTED)
        self.cell(PAGE_W - 2 * FRAME, 4, plain(f"Luna  ·  synthetic sample  ·  {self.sheet_title}"), align="L")
        self.set_xy(FRAME, PAGE_H - 9)
        self.cell(PAGE_W - 2 * FRAME, 4, f"Sheet {self.page_no()} of {{nb}}", align="R")


# ---------------------------------------------------------------- page 1: plan drawing

class Plan:
    """Model (x, y) in mm to paper (mm), y up on paper, centred in the plan area."""

    def __init__(self, scene: Scene):
        boxes = [e.box for e in scene.elements.values()]
        self.x0, self.x1 = min(b.min[0] for b in boxes), max(b.max[0] for b in boxes)
        self.y0, self.y1 = min(b.min[1] for b in boxes), max(b.max[1] for b in boxes)
        w, h = PLAN[2] - PLAN[0], PLAN[3] - PLAN[1]
        ext_x, ext_y = max(self.x1 - self.x0, 1), max(self.y1 - self.y0, 1)
        self.scale = next((s for s in SCALES if ext_x / s <= w - 8 and ext_y / s <= h - 8), None)
        if self.scale is None:  # bigger than 1:10000 on A4: fit exactly
            self.scale = max(ext_x / (w - 8), ext_y / (h - 8))
        self.ox = PLAN[0] + (w - ext_x / self.scale) / 2
        self.oy = PLAN[3] - (h - ext_y / self.scale) / 2  # paper y of model y0

    def px(self, x: float) -> float:
        return self.ox + (x - self.x0) / self.scale

    def py(self, y: float) -> float:
        return self.oy - (y - self.y0) / self.scale

    def rect(self, x0: float, y0: float, x1: float, y1: float, min_size: float = 0.0) -> tuple[float, float, float, float]:
        """Paper rectangle (left, top, width, height) for a model rectangle, at least min_size on each side."""
        left, right, top, bottom = self.px(x0), self.px(x1), self.py(y1), self.py(y0)
        if right - left < min_size:
            c = (left + right) / 2
            left, right = c - min_size / 2, c + min_size / 2
        if bottom - top < min_size:
            c = (top + bottom) / 2
            top, bottom = c - min_size / 2, c + min_size / 2
        return left, top, right - left, bottom - top


def _hits(r: tuple[float, float, float, float], placed: list[tuple[float, float, float, float]]) -> bool:
    x, y, w, h = r
    if x < PLAN[0] - 6 or x + w > SIDE_X - 2 or y < PLAN[1] - 6 or y + h > PLAN[3] + 2:
        return True
    return any(x < px + pw + 0.6 and px < x + w + 0.6 and y < py + ph + 0.6 and py < y + h + 0.6
               for px, py, pw, ph in placed)


def _tag(pdf: FPDF, x: float, y: float, text: str, fill, ink=(255, 255, 255), size: float = 6.5) -> None:
    pdf.set_font("Helvetica", "B", size)
    w = pdf.get_string_width(text) + 2.4
    pdf.set_fill_color(*fill)
    pdf.set_draw_color(*fill)
    pdf.set_line_width(0.2)
    pdf.rect(x, y, w, 3.8, style="DF", round_corners=True, corner_radius=0.8)
    pdf.set_text_color(*ink)
    pdf.text(x + 1.2, y + 2.85, text)


def _label_size(pdf: FPDF, text: str) -> tuple[float, float]:
    pdf.set_font("Helvetica", "B", 6.5)
    return pdf.get_string_width(text) + 2.2, 3.6


def _grid(pdf: FPDF, plan: Plan) -> None:
    span = max(plan.x1 - plan.x0, plan.y1 - plan.y0)
    step = next((s for s in GRID_STEPS if span / s <= 14), GRID_STEPS[-1])
    gx0, gx1 = (plan.x0 // step) * step, -(-plan.x1 // step) * step
    gy0, gy1 = (plan.y0 // step) * step, -(-plan.y1 // step) * step
    pdf.set_draw_color(*GRID)
    pdf.set_line_width(0.15)
    pdf.set_font("Helvetica", "", 5.5)
    pdf.set_text_color(*MUTED)
    top, bottom = max(plan.py(gy1), PLAN[1] - 4), min(plan.py(gy0), PLAN[3] + 3)
    left, right = max(plan.px(gx0), PLAN[0] - 4), min(plan.px(gx1), SIDE_X - 4)
    x = gx0
    while x <= gx1:
        p = plan.px(x)
        if left - 0.01 <= p <= right + 0.01:
            pdf.line(p, top, p, bottom)
            t = f"{int(x)}"
            pdf.text(p - pdf.get_string_width(t) / 2, bottom + 3.2, t)
        x += step
    y = gy0
    while y <= gy1:
        p = plan.py(y)
        if top - 0.01 <= p <= bottom + 0.01:
            pdf.line(left, p, right, p)
            t = f"{int(y)}"
            pdf.text(left - pdf.get_string_width(t) - 1.2, p + 1.0, t)
        y += step
    return step


def _axes_glyph(pdf: FPDF, x: float, y: float) -> None:
    pdf.set_draw_color(*INK)
    pdf.set_fill_color(*INK)
    pdf.set_line_width(0.3)
    pdf.line(x, y, x + 9, y)
    pdf.polygon([(x + 10, y), (x + 8.2, y - 0.8), (x + 8.2, y + 0.8)], style="F")
    pdf.line(x, y, x, y - 9)
    pdf.polygon([(x, y - 10), (x - 0.8, y - 8.2), (x + 0.8, y - 8.2)], style="F")
    pdf.set_font("Helvetica", "B", 6.5)
    pdf.set_text_color(*INK)
    pdf.text(x + 10.8, y + 1.0, "x")
    pdf.text(x - 0.9, y - 11, "y")


def _scale_bar(pdf: FPDF, plan: Plan, x: float, y: float) -> None:
    target = 45 * plan.scale  # about 45 mm on paper
    nice = [n * m for m in (100, 1000, 10000) for n in (1, 2, 5)]
    length = max([n for n in nice if n <= target] or [nice[0]])
    seg = length / 5 / plan.scale
    pdf.set_line_width(0.2)
    pdf.set_draw_color(*INK)
    for i in range(5):
        pdf.set_fill_color(*(INK if i % 2 == 0 else (255, 255, 255)))
        pdf.rect(x + i * seg, y, seg, 1.4, style="DF")
    pdf.set_font("Helvetica", "", 5.5)
    pdf.set_text_color(*INK)
    pdf.text(x - 0.6, y + 4.4, "0")
    end = f"{length / 1000:g} m"
    pdf.text(x + 5 * seg - pdf.get_string_width(end) / 2, y + 4.4, end)
    pdf.text(x + 5 * seg + 4, y + 1.4, f"1:{plan.scale:g}")


def _clash_zone(scene: Scene, a: str, b: str, pad_mm: float) -> tuple[float, float, float, float]:
    """Plan rectangle (model mm) where two elements meet: their plan overlap, or the gap between them."""
    ba, bb = scene.elements[a].box, scene.elements[b].box
    lo, hi = [], []
    for i in range(2):
        l, h = max(ba.min[i], bb.min[i]), min(ba.max[i], bb.max[i])
        if l > h:
            l, h = h, l
        lo.append(l - pad_mm)
        hi.append(h + pad_mm)
    return lo[0], lo[1], hi[0], hi[1]


def draw_plan_page(pdf: SheetPDF, scene: Scene, title: str, clashes: list) -> None:
    pdf.add_page()
    plan = Plan(scene)
    # frame, side column, header
    pdf.set_draw_color(*INK)
    pdf.set_line_width(0.5)
    pdf.rect(FRAME, FRAME, PAGE_W - 2 * FRAME, PAGE_H - 2 * FRAME - 2)
    pdf.set_line_width(0.3)
    pdf.line(SIDE_X, FRAME, SIDE_X, PAGE_H - FRAME - 2)
    pdf.set_text_color(*INK)
    pdf.set_font("Helvetica", "B", 10)
    pdf.text(FRAME + 4, FRAME + 6.5, "PLAN  -  CEILING VOID (TOP VIEW)")
    pdf.set_font("Helvetica", "", 7)
    pdf.set_text_color(*MUTED)
    pdf.text(FRAME + 4, FRAME + 10.5, plain(f"{len(scene.elements)} elements drawn in plan (x, y). "
                                            "Dimensions in mm. Plan rectangles show where elements run, not their heights."))

    step = _grid(pdf, plan)

    # elements: structure first, then services from low to high (a top view sees the highest last)
    order = sorted(scene.elements.values(), key=lambda e: (e.system != "structure", e.box.max[2], e.id))
    notes: list[tuple[float, float, float, float]] = []
    for e in order:
        rgb = COLOUR[e.system]
        x, y, w, h = plan.rect(e.box.min[0], e.box.min[1], e.box.max[0], e.box.max[1], min_size=0.7)
        with pdf.local_context(fill_opacity=0.42 if e.system == "structure" else 0.32):
            pdf.set_fill_color(*rgb)
            pdf.rect(x, y, w, h, style="F")
        pdf.set_draw_color(*tint(rgb, -0.15))
        pdf.set_line_width(0.3 if e.system != "structure" else 0.4)
        pdf.rect(x, y, w, h, style="D")
        if e.openings:
            notes.append(_openings_marker(pdf, plan, e))

    # clash zones and tags
    placed: list[tuple[float, float, float, float]] = []  # tags and labels already on the sheet
    zones: list[tuple[float, float, float, float]] = list(notes)  # labels keep out of clash zones and notes
    pad = 2.0 * plan.scale  # 2 mm on paper around each zone
    for c in clashes:
        zx0, zy0, zx1, zy1 = _clash_zone(scene, c.a, c.b, pad)
        x, y, w, h = plan.rect(zx0, zy0, zx1, zy1, min_size=4.0)
        pdf.set_draw_color(*CLASH)
        pdf.set_line_width(0.55)
        pdf.set_dash_pattern(dash=1.4, gap=0.9)
        pdf.rect(x, y, w, h, style="D")
        pdf.set_dash_pattern()
        zones.append((x, y, w, h))
        pdf.set_font("Helvetica", "B", 6.5)
        tw = pdf.get_string_width(c.id) + 2.4
        spots = [(x + w - 0.6, y - 3.4), (x - tw + 0.6, y - 3.4), (x + w - 0.6, y + h - 0.4),
                 (x - tw + 0.6, y + h - 0.4), (x + w + 0.8, y + h / 2 - 1.9), (x - tw - 0.8, y + h / 2 - 1.9)]
        tx, ty = next((s for s in spots if not _hits((s[0], s[1], tw, 3.8), placed)), spots[0])
        _tag(pdf, tx, ty, c.id, CLASH)
        placed.append((tx, ty, tw, 3.8))

    # element labels, placed along each element where they do not cover a tag or another label
    for e in sorted(scene.elements.values(), key=lambda e: (e.system == "structure", e.id)):
        lw, lh = _label_size(pdf, e.id)
        cx0, cy0 = plan.px(e.box.min[0]), plan.py(e.box.max[1])
        cx1, cy1 = plan.px(e.box.max[0]), plan.py(e.box.min[1])
        if e.axis == "z" or (cx1 - cx0 < 6 and cy1 - cy0 < 6):
            mx, my = (cx0 + cx1) / 2, (cy0 + cy1) / 2
            spots = [(cx1 + 0.8, my - lh / 2), (cx0 - lw - 0.8, my - lh / 2), (mx - lw / 2, cy0 - lh - 0.8),
                     (mx - lw / 2, cy1 + 0.8)]
        else:
            along_x = (cx1 - cx0) >= (cy1 - cy0)
            spots = []
            for f in (0.5, 0.32, 0.68, 0.18, 0.82, 0.08, 0.92, 0.42, 0.58):
                if along_x:
                    spots.append((cx0 + (cx1 - cx0) * f - lw / 2, (cy0 + cy1) / 2 - lh / 2))
                else:
                    spots.append(((cx0 + cx1) / 2 - lw / 2, cy1 - (cy1 - cy0) * f - lh / 2))
        others = [plan.rect(o.box.min[0], o.box.min[1], o.box.max[0], o.box.max[1])
                  for o in scene.elements.values() if o.id != e.id]
        # best spot: clear of labels, tags, zones and other elements; then relax one rule at a time
        lx, ly = next((s for keep_out in (placed + zones + others, placed + zones, placed)
                       for s in spots if not _hits((s[0], s[1], lw, lh), keep_out)), spots[0])
        rgb = COLOUR[e.system]
        pdf.set_fill_color(255, 255, 255)
        pdf.set_draw_color(*tint(rgb, -0.1))
        pdf.set_line_width(0.25)
        pdf.rect(lx, ly, lw, lh, style="DF", round_corners=True, corner_radius=0.7)
        pdf.set_font("Helvetica", "B", 6.5)
        pdf.set_text_color(*tint(rgb, -0.45))
        pdf.text(lx + 1.1, ly + 2.65, e.id)
        placed.append((lx, ly, lw, lh))

    _axes_glyph(pdf, FRAME + 6, PAGE_H - FRAME - 7)
    _scale_bar(pdf, plan, FRAME + 26, PAGE_H - FRAME - 8.5)
    pdf.set_font("Helvetica", "", 5.5)
    pdf.set_text_color(*MUTED)
    pdf.text(FRAME + 100, PAGE_H - FRAME - 4.6, f"Grid {step} mm")

    _side_column(pdf, scene, title, clashes, plan)


def _openings_marker(pdf: FPDF, plan: Plan, e: Element) -> tuple[float, float, float, float]:
    """A dashed bracket beside a beam: where its web may take openings, and how big."""
    z0, z1 = e.openings.zone
    pdf.set_draw_color(*tint(COLOUR["structure"], -0.4))
    pdf.set_line_width(0.25)
    pdf.set_dash_pattern(dash=0.8, gap=0.6)
    pdf.set_font("Helvetica", "I", 5.5)
    pdf.set_text_color(*tint(COLOUR["structure"], -0.4))
    text = f"web openings up to {e.openings.max_size_mm} mm"
    if e.axis == "x":
        y = plan.py(e.box.min[1]) + 1.6
        a, b = plan.px(z0), plan.px(z1)
        pdf.line(a, y, b, y)
        pdf.set_dash_pattern()
        pdf.line(a, y - 0.9, a, y + 0.9)
        pdf.line(b, y - 0.9, b, y + 0.9)
        tx, ty = a + 1.0, y + 3.0
    else:
        x = plan.px(e.box.max[0]) + 1.6
        a, b = plan.py(z0), plan.py(z1)
        pdf.line(x, a, x, b)
        pdf.set_dash_pattern()
        pdf.line(x - 0.9, a, x + 0.9, a)
        pdf.line(x - 0.9, b, x + 0.9, b)
        tx, ty = x + 1.4, (a + b) / 2 + 1.0
    return _backed_text(pdf, tx, ty, text)


def _backed_text(pdf: FPDF, x: float, y: float, text: str) -> tuple[float, float, float, float]:
    """Text on a faint white backing so lines under it do not cut through; returns its rectangle."""
    w = pdf.get_string_width(text)
    with pdf.local_context(fill_opacity=0.85):
        pdf.set_fill_color(255, 255, 255)
        pdf.rect(x - 0.5, y - 2.3, w + 1.0, 3.0, style="F")
    pdf.text(x, y, text)
    return x - 0.5, y - 2.3, w + 1.0, 3.0


def _side_column(pdf: SheetPDF, scene: Scene, title: str, clashes: list, plan: Plan) -> None:
    x, w = SIDE_X + 4, PAGE_W - FRAME - SIDE_X - 8
    y = FRAME + 6.5
    pdf.set_text_color(*INK)
    pdf.set_font("Helvetica", "B", 8)
    pdf.text(x, y, "LEGEND")
    y += 4
    pdf.set_font("Helvetica", "", 7)
    for system, label, rgb in SYSTEMS:
        with pdf.local_context(fill_opacity=0.42 if system == "structure" else 0.32):
            pdf.set_fill_color(*rgb)
            pdf.rect(x, y, 9, 3.6, style="F")
        pdf.set_draw_color(*tint(rgb, -0.15))
        pdf.set_line_width(0.3)
        pdf.rect(x, y, 9, 3.6, style="D")
        pdf.set_text_color(*INK)
        pdf.text(x + 12, y + 2.7, label)
        y += 5.2
    pdf.set_draw_color(*CLASH)
    pdf.set_line_width(0.55)
    pdf.set_dash_pattern(dash=1.4, gap=0.9)
    pdf.rect(x, y, 9, 3.6, style="D")
    pdf.set_dash_pattern()
    pdf.set_text_color(*INK)
    pdf.text(x + 12, y + 2.7, "Clash zone, tagged C1, C2, ...")
    y += 5.2
    pdf.set_fill_color(255, 255, 255)
    pdf.set_draw_color(*MUTED)
    pdf.set_line_width(0.25)
    pdf.rect(x, y, 9, 3.6, style="DF", round_corners=True, corner_radius=0.7)
    pdf.set_font("Helvetica", "B", 6)
    pdf.set_text_color(*MUTED)
    pdf.text(x + 2.3, y + 2.6, "ID")
    pdf.set_font("Helvetica", "", 7)
    pdf.set_text_color(*INK)
    pdf.text(x + 12, y + 2.7, "Element id (see the schedule)")
    y += 9

    pdf.set_font("Helvetica", "B", 8)
    pdf.text(x, y, f"CLASHES FOUND BY LUNA ({len(clashes)})")
    y += 4.5
    pdf.set_font("Helvetica", "", 6.8)
    shown = clashes[:9]
    for c in shown:
        what = "hard clash" if c.kind == "hard" else f"clearance {c.gap_mm} mm, needs {c.required_mm}"
        _tag(pdf, x, y - 2.9, c.id, CLASH, size=6)
        pdf.set_font("Helvetica", "", 6.8)
        pdf.set_text_color(*INK)
        pdf.text(x + 9, y, plain(f"{c.a} / {c.b}   {what}"))
        y += 4.6
    if len(clashes) > len(shown):
        pdf.set_text_color(*MUTED)
        pdf.text(x, y, f"+ {len(clashes) - len(shown)} more")
        y += 4.6
    if not clashes:
        pdf.set_text_color(*MUTED)
        pdf.text(x, y, "None")
        y += 4.6

    # the note: why the schedule matters
    y = max(y + 2, 118)
    pdf.set_fill_color(255, 248, 225)
    pdf.set_draw_color(*tint(COLOUR["electrical"], -0.2))
    pdf.set_line_width(0.35)
    pdf.rect(x, y, w, 19, style="DF")
    pdf.set_xy(x + 2, y + 2)
    pdf.set_font("Helvetica", "B", 7.5)
    pdf.set_text_color(*INK)
    pdf.cell(w - 4, 3.6, "Heights are in the element schedule")
    pdf.set_xy(x + 2, y + 6.2)
    pdf.set_font("Helvetica", "", 6.5)
    pdf.multi_cell(w - 4, 3.0, "A plan drawing has no heights. Luna reads the element schedule "
                                "(sheet 2) and checks clashes in 3D from it.")

    # title block
    tb_top = 152.0
    rows = [(tb_top, 20.0), (tb_top + 20, 7.0), (tb_top + 27, 7.0), (tb_top + 34, 7.0)]
    pdf.set_draw_color(*INK)
    pdf.set_line_width(0.3)
    pdf.line(SIDE_X, tb_top, PAGE_W - FRAME, tb_top)
    for top, _ in rows[1:]:
        pdf.line(SIDE_X, top, PAGE_W - FRAME, top)
    pdf.set_text_color(*MUTED)
    pdf.set_font("Helvetica", "", 5.5)
    pdf.text(x, tb_top + 3.2, "DRAWING")
    pdf.set_text_color(*INK)
    pdf.set_font("Helvetica", "B", 9.5)
    pdf.set_xy(x - pdf.c_margin, tb_top + 4.4)
    pdf.multi_cell(w + 2 * pdf.c_margin, 4.2, plain(title))
    info = [
        ("", "Synthetic sample · Luna"),
        ("", f"Plan view · Scale 1:{plan.scale:g} at A4 · Units mm"),
        ("", f"Void {scene.void_bottom}-{scene.void_top} mm · Sheet 1 of {{nb}}"),
    ]
    pdf.set_font("Helvetica", "", 7)
    for (top, h), (_, text) in zip(rows[1:], info):
        pdf.set_xy(x - pdf.c_margin, top)
        pdf.cell(w, h, plain(text))  # cell, not text(): the {nb} page-count alias is filled in cells


# ---------------------------------------------------------------- page 2+: meta lines and the schedule

def draw_schedule(pdf: SheetPDF, scene: Scene, title: str, repeat_header: bool) -> None:
    pdf.add_page()
    left = FRAME + 4
    width = PAGE_W - 2 * left
    pdf.set_xy(left, FRAME + 2)
    pdf.set_text_color(*INK)
    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(width, 6, "ELEMENT SCHEDULE", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 7.5)
    pdf.set_text_color(*MUTED)
    pdf.cell(width, 4.5, "Luna reads this sheet. Each element is an axis-aligned box from (min_x, min_y, min_z) to "
                         "(max_x, max_y, max_z) in mm, z up.", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(2.5)

    meta = [("Title", plain(title)), ("Description", plain(scene.description)),
            ("Void", f"{scene.void_bottom}-{scene.void_top}"), ("Clearance", str(scene.default_clearance_mm))]
    if scene.clearance_rules:
        meta.append(("Clearance rule", clearance_rule_text(scene)))
    key_w = 26
    for key, value in meta:
        if not value:
            continue
        y = pdf.get_y()
        pdf.set_x(left)
        pdf.set_font("Helvetica", "B", 8)
        pdf.set_text_color(*INK)
        pdf.cell(key_w, 4.2, f"{key}:")
        pdf.set_xy(left + key_w, y)
        pdf.set_font("Helvetica", "", 8)
        pdf.multi_cell(width - key_w, 4.2, value, new_x="LMARGIN", new_y="NEXT")
    pdf.ln(3)

    rows = [schedule_row(e) for e in scene.elements.values()]
    widths = _column_widths(pdf, rows, width)
    align = ["RIGHT" if c in NUMERIC else ("CENTER" if c in {"axis", "can_resize", "movable"} else "LEFT")
             for c in COLUMNS]
    pdf.set_draw_color(90, 90, 90)
    pdf.set_line_width(0.2)
    pdf.set_text_color(*INK)
    pdf.set_fill_color(255, 255, 255)
    pdf.set_font("Helvetica", "", 7)
    with pdf.table(width=width, col_widths=widths, text_align=align, line_height=3.6, padding=(0.8, 1.0),
                   borders_layout="ALL", first_row_as_headings=True, repeat_headings=1 if repeat_header else 0,
                   headings_style=FontFace(emphasis="BOLD", size_pt=6.5, fill_color=(228, 232, 238)),
                   cell_fill_color=(247, 248, 250), cell_fill_mode="ROWS", v_align="MIDDLE",
                   align="LEFT") as table:
        head = table.row()
        for c in COLUMNS:
            head.cell(c, align="CENTER")
        for r in rows:
            row = table.row()
            for v in r:
                row.cell(v)


def _column_widths(pdf: FPDF, rows: list[list[str]], total: float) -> list[float]:
    """Every column fits its header on one line (headers must not wrap); the name column takes the rest."""
    widths = []
    for i, c in enumerate(COLUMNS):
        pdf.set_font("Helvetica", "B", 6.5)
        need = pdf.get_string_width(c)
        pdf.set_font("Helvetica", "", 7)
        if c != "name":
            need = max([need] + [pdf.get_string_width(r[i]) for r in rows])
        widths.append(need + 3.2)
    name = COLUMNS.index("name")
    widths[name] = max(total - (sum(widths) - widths[name]), 30)
    return widths


# ---------------------------------------------------------------- entry points

def build_pdf(scene_data: dict, title: str | None = None, *, repeat_header: bool = True) -> bytes:
    """The sample PDF for a scene dict (scene JSON format) as bytes."""
    scene = scene_from_dict(scene_data)
    title = title or scene.title
    clashes = detect(scene)
    pdf = SheetPDF(title)
    draw_plan_page(pdf, scene, title, clashes)
    draw_schedule(pdf, scene, title, repeat_header)
    return bytes(pdf.output())


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Make a Luna sample PDF: plan drawing + element schedule.")
    ap.add_argument("scene", type=Path, help="scene JSON file (for example scenes/S08.json)")
    ap.add_argument("out", type=Path, help="PDF to write")
    ap.add_argument("--title", help="title for the drawing and the schedule (default: the scene title)")
    ap.add_argument("--no-repeat-header", action="store_true",
                    help="do not repeat the schedule header row on continuation pages")
    args = ap.parse_args(argv)
    data = json.loads(args.scene.read_text())
    pdf = build_pdf(data, args.title, repeat_header=not args.no_repeat_header)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_bytes(pdf)
    scene = scene_from_dict(data)
    print(f"wrote {args.out}: {len(scene.elements)} elements, {len(detect(scene))} clashes, {len(pdf):,} bytes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
