"""Document bundles: one engagement's supporting documents, addressable by (doc_id, line)."""
from __future__ import annotations

import io
import zipfile
from pathlib import Path
from xml.etree import ElementTree
from typing import Literal

import yaml
from pydantic import BaseModel

DocType = Literal["meeting_notes", "transcript", "email", "deck", "requirements", "internal_notes", "other"]
TEXT_SUFFIXES = {".md", ".txt"}
SUPPORTED = TEXT_SUFFIXES | {".docx"}
MAX_DOCX_XML_BYTES = 20_000_000  # uncompressed word/document.xml; guards against zip bombs
_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


class BundleError(Exception):
    pass


class DocxError(ValueError):
    pass


def docx_lines(raw: bytes) -> list[str]:
    """Body text of a Word .docx, one line per paragraph and one per table row ("cell | cell").

    Tracked insertions are kept and deletions dropped (the document as it would read if accepted).
    Headers, footers, footnotes, comments and images are not read.
    """
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            info = z.getinfo("word/document.xml")
            if info.file_size > MAX_DOCX_XML_BYTES:
                raise DocxError(f"too large ({info.file_size:,} bytes of text XML)")
            xml = z.read(info)
    except (zipfile.BadZipFile, KeyError):
        raise DocxError("not a valid Word file (.docx)")
    if b"<!DOCTYPE" in xml[:4096].upper():
        raise DocxError("not a valid Word file (unexpected DOCTYPE)")
    try:
        root = ElementTree.fromstring(xml)
    except ElementTree.ParseError:
        raise DocxError("not a valid Word file (unreadable XML)")
    body = root.find(f"{_W}body")
    if body is None:
        raise DocxError("not a valid Word file (no body)")

    def para_lines(p) -> list[str]:
        parts: list[str] = []
        for el in p.iter():
            if el.tag == f"{_W}t":
                parts.append(el.text or "")
            elif el.tag == f"{_W}tab":
                parts.append("\t")
            elif el.tag in (f"{_W}br", f"{_W}cr"):
                parts.append("\n")
        return "".join(parts).split("\n")

    lines: list[str] = []

    def walk(parent) -> None:
        for block in parent:
            if block.tag == f"{_W}p":
                lines.extend(para_lines(block))
            elif block.tag == f"{_W}tbl":
                table(block)
            elif block.tag != f"{_W}sectPr":
                walk(block)  # content controls (w:sdt), custom XML and similar wrappers

    def table(block) -> None:
        for row in block.iter(f"{_W}tr"):
            cells = []
            for tc in row.findall(f"{_W}tc"):
                text = " ".join(" ".join(para_lines(p)) for p in tc.iter(f"{_W}p"))
                cells.append(" ".join(text.split()))  # one line per row: collapse cell whitespace
            lines.append(" | ".join(cells))

    walk(body)
    while lines and not lines[-1].strip():
        lines.pop()
    return lines


class Document(BaseModel):
    doc_id: str
    path: Path
    doc_type: DocType = "other"
    date: str | None = None
    author: str | None = None
    lines: list[str]

    def line(self, n: int) -> str:
        """1-indexed line."""
        return self.lines[n - 1]


class Bundle(BaseModel):
    name: str
    docs: dict[str, Document]
    warnings: list[str] = []

    def read_lines(self, doc_id: str, start: int, end: int) -> str:
        doc = self.docs[doc_id]  # KeyError for unknown doc
        lo, hi = max(start, 1), min(end, len(doc.lines))
        return "\n".join(f"{n}: {doc.line(n)}" for n in range(lo, hi + 1))


def load_bundle(path: Path) -> Bundle:
    path = Path(path)
    docs_dir = path / "docs"
    manifest_path = path / "manifest.yaml"
    manifest = yaml.safe_load(manifest_path.read_text(encoding="utf-8")) or {} if manifest_path.exists() else {}
    docs: dict[str, Document] = {}
    warnings: list[str] = []
    for f in sorted(docs_dir.iterdir()) if docs_dir.is_dir() else []:
        if not f.is_file():
            continue
        if f.suffix.lower() not in SUPPORTED:
            warnings.append(f"{f.name}: unsupported format, skipped")
            continue
        raw = f.read_bytes()
        if f.suffix.lower() == ".docx":
            try:
                lines = docx_lines(raw)
            except DocxError as e:
                warnings.append(f"{f.name}: {e}, skipped")
                continue
        else:
            try:
                text = raw.decode("utf-8")
            except UnicodeDecodeError:
                text = raw.decode("utf-8", errors="replace")
                warnings.append(f"{f.name}: not valid UTF-8, undecodable bytes replaced")
            lines = text.splitlines()
        if not any(line.strip() for line in lines):
            warnings.append(f"{f.name}: empty, skipped")
            continue
        meta = manifest.get(f.name) or {}
        docs[f.stem] = Document(
            doc_id=f.stem,
            path=f,
            doc_type=meta.get("type", "other"),
            date=str(meta["date"]) if meta.get("date") else None,
            author=meta.get("author"),
            lines=lines,
        )
    if not docs:
        raise BundleError(f"no supported documents in {docs_dir}")
    return Bundle(name=path.name, docs=docs, warnings=warnings)
