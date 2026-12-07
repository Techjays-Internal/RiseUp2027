"""PDF import: read the element schedule table in a PDF.

A plan drawing's lines carry no heights, so Luna cannot check clashes in 3D from the drawing alone.
It reads a ruled table (the element schedule) with the same columns as the CSV format; the drawing
pages are there for people. Meta lines ("Title: ...", "Void: 2700-3600", ...) can sit anywhere in the text.
"""
from __future__ import annotations

import io
import re

import pdfplumber
from pdfminer.pdfdocument import PDFEncryptionError, PDFPasswordIncorrect

from . import ImportFailed, Imported, clean_text
from .table import norm_header, rows_to_scene

MAX_PAGES = 40
# A table is the element schedule when its header row has all of these (after norm_header).
SCHEDULE_KEYS = {"id", "system", "kind", "min_x", "min_y", "min_z", "max_x", "max_y", "max_z"}
NO_TABLE = ("No element schedule table found. Luna reads a table with columns id, name, system, kind, "
            "min_x … max_z; a drawing alone has no heights.")

_META_LINE = re.compile(
    r"^\s*#?\s*(title|description|void|clearance[ _-]*rules?|clearance|storeys?)\s*:\s*(.*?)\s*$", re.IGNORECASE)
_INDENT_PT = 4  # a wrapped meta value continues on lines indented at least this far past the key


def _is_pdf(data: bytes) -> bool:
    return b"%PDF-" in data[:1024]


def _cell(value) -> str:
    """Cell text on one line: pdfplumber gives None for empty cells and '\\n' where text wrapped."""
    return " ".join(str(value).split()) if value is not None else ""


def _meta_key(raw: str) -> str:
    key = norm_header(raw)
    if key == "storeys":
        return "storey"
    return "clearance_rule" if key.startswith("clearance_rule") else key


def _read_meta(page, meta: dict[str, str]) -> None:
    """Collect 'Key: value' lines; a value may wrap onto following lines with a hanging indent."""
    lines = page.extract_text_lines(strip=True, return_chars=False)
    i = 0
    while i < len(lines):
        m = _META_LINE.match(lines[i]["text"])
        if not m:
            i += 1
            continue
        key, parts, last = _meta_key(m.group(1)), [m.group(2)], lines[i]
        j = i + 1
        while j < len(lines):
            nxt = lines[j]
            height = last["bottom"] - last["top"]
            if (_META_LINE.match(nxt["text"]) or nxt["x0"] < lines[i]["x0"] + _INDENT_PT
                    or nxt["top"] - last["bottom"] > height):
                break
            parts.append(nxt["text"])
            last = nxt
            j += 1
        value = clean_text(" ".join(p for p in parts if p))
        if value and key == "storey":  # one line per storey (a building): keep them all
            meta[key] = (meta.get(key, "") + "\n" + value).strip("\n")
        elif value and key not in meta:
            meta[key] = value
        i = j


def _schedule_rows(page, state: dict, rows: list[dict[str, str]]) -> None:
    """Add this page's schedule rows. state['header'] is the last schedule header seen, for continued tables."""
    for n, table in enumerate(page.extract_tables()):
        body = [[_cell(c) for c in r] for r in table if r]
        body = [r for r in body if any(r)]
        if not body:
            continue
        header = [norm_header(c) for c in body[0]]
        if SCHEDULE_KEYS <= set(header):
            state["header"] = header
            body = body[1:]
        elif not (n == 0 and state["header"] and len(body[0]) == len(state["header"])):
            continue  # a title block, legend or other table: not part of the schedule
        cols = state["header"]
        for r in body:
            if [norm_header(c) for c in r] == cols:
                continue  # the header repeated on a later page
            rows.append({k: v for k, v in zip(cols, r) if k})


def read_pdf(data: bytes) -> tuple[list[dict[str, str]], dict[str, str]]:
    """Schedule rows (column name -> cell text) and meta values from a PDF. Raises ImportFailed."""
    if not _is_pdf(data):
        raise ImportFailed("This file is not a PDF (it does not start with %PDF). Export the drawing as PDF and try again.")
    try:
        pdf = pdfplumber.open(io.BytesIO(data))
    except Exception as ex:  # pdfminer wraps its errors differently per version; inspect the chain
        if _encrypted(ex):
            raise ImportFailed("The PDF is password-protected. Save a copy without a password and upload that.") from None
        raise ImportFailed("The PDF could not be read; it may be damaged. Export it again and retry.") from None
    rows: list[dict[str, str]] = []
    meta: dict[str, str] = {}
    with pdf:
        try:
            pages = pdf.pages
        except Exception as ex:
            if _encrypted(ex):
                raise ImportFailed("The PDF is password-protected. Save a copy without a password and upload that.") from None
            raise ImportFailed("The PDF could not be read; it may be damaged. Export it again and retry.") from None
        if len(pages) > MAX_PAGES:
            raise ImportFailed(f"The PDF has {len(pages)} pages; Luna reads up to {MAX_PAGES}. "
                               "Upload just the element schedule pages.")
        state: dict = {"header": None}
        for number, page in enumerate(pages, start=1):
            try:
                _read_meta(page, meta)
                _schedule_rows(page, state, rows)
            except ImportFailed:
                raise
            except Exception:
                raise ImportFailed(f"Page {number} of the PDF could not be read; it may be damaged.") from None
            finally:
                page.close()
    if state["header"] is None:
        raise ImportFailed(NO_TABLE)
    return rows, meta


def _encrypted(ex: BaseException | None) -> bool:
    for _ in range(10):  # walk the cause chain (bounded)
        if ex is None:
            return False
        if isinstance(ex, (PDFPasswordIncorrect, PDFEncryptionError)) or "password" in str(ex).lower():
            return True
        ex = ex.__cause__ or ex.__context__ or (ex.args[0] if ex.args and isinstance(ex.args[0], BaseException) else None)
    return False


def parse_pdf(data: bytes, filename: str) -> Imported:
    """The scene in a PDF's element schedule. Raises ImportFailed with a message for the user."""
    rows, meta = read_pdf(data)
    if not rows:
        raise ImportFailed("The element schedule table has no rows.")
    return rows_to_scene(rows, meta, "pdf")
