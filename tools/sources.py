"""Shared helpers: resolve a source reference to its text, and pull numbers and dates out of text.

Source references used across the build (one per pair of brackets in a narrative)
  P:sow.md#5.1                          a clause of the statement of work
  S:standups/2026-12-02.md#p3           one person's update in a standup
  R:sprints/sprint-11.md#s3             a section of a sprint report
  M:mail/2026-11-23-carrier-master-data.md#m5   one mail message
  H:steerco-history.md#h2               the minutes of one SteerCo
  T:YF-241                              one ticket in tickets.csv
  D:pilot.csv                           a data file the code measures (ROI only)
  K:schedule.slack_days                 a fact the code computed (narratives only; see engine/compute.py)
"""
from __future__ import annotations

import csv
import io
import re
from datetime import date
from decimal import Decimal, InvalidOperation
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"

NUM_RE = re.compile(r"(?<![\w.])\d[\d,]*(?:\.\d+)?")
K_SUFFIX_RE = re.compile(r"(?<![\w.])(\d[\d,]*(?:\.\d+)?)\s?[kK]\b")
REF_RE = re.compile(r"\[(?P<kind>[PSRMHTDK]):(?P<body>[^\]\s]+)\]")
SRC_KINDS = "PSRMHTD"


def numbers_in(text: str, k_suffix: bool = False) -> set[Decimal]:
    """Every number written in digits; with k_suffix, '200k' also counts as 200000."""
    out = set()
    for m in NUM_RE.finditer(text):
        raw = m.group().rstrip(",").replace(",", "")
        try:
            out.add(Decimal(raw))
        except InvalidOperation:
            pass
    if k_suffix:
        for m in K_SUFFIX_RE.finditer(text):
            try:
                out.add(Decimal(m.group(1).replace(",", "")) * 1000)
            except InvalidOperation:
                pass
    return out


def split_ref(ref: str):
    """'P:sow.md#5.1' -> ('P', 'sow.md', '5.1'); 'T:YF-241' -> ('T', 'YF-241', '')."""
    kind, _, rest = ref.partition(":")
    path, _, anchor = rest.partition("#")
    return kind, path, anchor


@lru_cache(maxsize=None)
def file_text(rel_path: str) -> str:
    return (DATA / rel_path).read_text(encoding="utf-8")


def section_text(rel_path: str, anchor: str) -> str | None:
    """Text of the '## <anchor>' section (heading included) up to the next '## ' heading."""
    lines = file_text(rel_path).splitlines()
    head = re.compile(rf"^##\s+{re.escape(anchor)}(\s|$)")
    for i, line in enumerate(lines):
        if head.match(line):
            body = [line]
            for nxt in lines[i + 1:]:
                if nxt.startswith("## ") or nxt.startswith("# "):
                    break
                body.append(nxt)
            return "\n".join(body)
    return None


@lru_cache(maxsize=None)
def tickets() -> dict[str, dict]:
    rows = csv.DictReader(io.StringIO(file_text("tickets.csv")))
    return {r["id"]: r for r in rows}


def ticket_text(tid: str) -> str | None:
    row = tickets().get(tid)
    if not row:
        return None
    return " | ".join(f"{k}: {v}" for k, v in row.items())


def ref_text(ref: str) -> str | None:
    """Text behind a P, S, R, M, H, T or D reference, or None when it does not resolve."""
    kind, path, anchor = split_ref(ref)
    if ".." in path:
        return None
    try:
        if kind == "T":
            return ticket_text(path)
        if kind == "D":
            return file_text(path) if path.endswith(".csv") else None
        if kind == "P" and path == "sow.md" and anchor:
            return section_text(path, anchor)
        if kind == "S" and path.startswith("standups/") and anchor:
            return section_text(path, anchor)
        if kind == "R" and path.startswith("sprints/") and anchor:
            return section_text(path, anchor)
        if kind == "M" and path.startswith("mail/") and anchor:
            return section_text(path, anchor)
        if kind == "H" and path == "steerco-history.md" and anchor:
            return section_text(path, anchor)
    except (FileNotFoundError, OSError):
        return None
    return None


def squash(text: str) -> str:
    """Collapse whitespace and straighten quotes so a quote can be matched word for word."""
    text = text.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    return re.sub(r"\s+", " ", text).strip()


def date_forms(iso: str) -> list[str]:
    d = date.fromisoformat(iso)
    return [f"{d.day} {d:%B %Y}", f"{d.day} {d:%B}", f"{d.day} {d:%b %Y}", f"{d.day} {d:%b}", iso]


def long_date(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{d.day} {d:%B %Y}"
