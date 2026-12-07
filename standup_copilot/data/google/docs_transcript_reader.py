"""Extracts the "Transcript" tab of a Google Doc as plain text."""
import re

from googleapiclient.errors import HttpError

from standup_copilot.data.google.http import execute_read

_TAB_TITLE = "transcript"


class DocAccessError(Exception):
    """The Doc is not readable (403 forbidden / 404 not found)."""

    def __init__(self, doc_id: str, status: int):
        super().__init__(f"Cannot read Google Doc {doc_id}: HTTP {status}")
        self.doc_id = doc_id
        self.status = status


def _find_tab(tabs: list[dict]) -> dict | None:
    for t in tabs:
        title = t.get("tabProperties", {}).get("title", "")
        if title.strip().lower() == _TAB_TITLE:
            return t
        found = _find_tab(t.get("childTabs", []))
        if found is not None:
            return found
    return None


def _cell_text(cell: dict) -> str:
    """Cell paragraphs joined by a single space so a row stays on one line."""
    return " ".join(_flatten(cell.get("content", [])).split())


def _element_text(e: dict) -> str:
    """A paragraph element: text runs, person chips (name, else email), rich links."""
    if "textRun" in e:
        return e["textRun"].get("content", "")
    if "person" in e:
        props = e["person"].get("personProperties", {})
        return props.get("name") or props.get("email") or ""
    if "richLink" in e:
        props = e["richLink"].get("richLinkProperties", {})
        return props.get("title") or props.get("uri") or ""
    return ""


def _flatten(elements: list[dict]) -> str:
    out: list[str] = []
    for el in elements:
        if "paragraph" in el:
            out.append("".join(
                _element_text(e) for e in el["paragraph"].get("elements", [])
            ))
        elif "table" in el:
            for row in el["table"].get("tableRows", []):
                cells = [_cell_text(c) for c in row.get("tableCells", [])]
                out.append("\t".join(cells) + "\n")
    return "".join(out)


class GoogleDocsTranscriptReader:
    def __init__(self, docs_service):
        self._docs = docs_service

    def read(self, doc_id: str) -> str | None:
        try:
            doc = execute_read(self._docs.documents().get(
                documentId=doc_id, includeTabsContent=True))
        except HttpError as exc:
            status = int(exc.resp.status)
            if status in (403, 404):
                raise DocAccessError(doc_id, status) from exc
            raise
        tab = _find_tab(doc.get("tabs", []))
        if tab is None:
            return None
        body = tab.get("documentTab", {}).get("body", {}).get("content", [])
        text = re.sub(r"\n{3,}", "\n\n", _flatten(body)).strip()
        return text or None
