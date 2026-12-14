"""Compiled mail and links kept as files, one folder per compiler version.

    <root>/<compiler version>/extracted.jsonl   one reading per line
    <root>/<compiler version>/links.jsonl       one link answer per line

Whole lines are only ever added. Each is written and flushed to disk
before the next mail starts, so a run that is killed loses at most the
mail it was on. A last line cut off by such a stop is ignored when
reading and removed by the next save.
"""

import os
import pathlib

import pydantic

from utility_driven_rag_agent.gathering.application import extraction

_EXTRACTED = "extracted.jsonl"
_LINKS = "links.jsonl"


class CorruptStoreError(Exception):
    """A line that is not the last one cannot be read."""


def _read[Record: pydantic.BaseModel](
    path: pathlib.Path, shape: type[Record]
) -> list[Record]:
    if not path.is_file():
        return []
    lines = path.read_text("utf-8").split("\n")
    found: list[Record] = []
    for number, line in enumerate(lines, start=1):
        if not line.strip():
            continue
        try:
            found.append(shape.model_validate_json(line))
        except pydantic.ValidationError as error:
            if number == len(lines):
                # The stop came while this line was being written.
                continue
            raise CorruptStoreError(f"{path}, line {number}") from error
    return found


def _append(path: pathlib.Path, record: pydantic.BaseModel) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_file():
        # Drop a last line an earlier stop cut off. Nothing ever read it.
        whole = path.read_bytes()
        clean = whole[: whole.rfind(b"\n") + 1]
        if len(clean) != len(whole):
            with path.open("r+b") as existing:
                existing.truncate(len(clean))
    with path.open("a", encoding="utf-8") as out:
        out.write(record.model_dump_json() + "\n")
        out.flush()
        os.fsync(out.fileno())


class FileCompileStore:
    """CompileStore on JSONL files under one root folder."""

    def __init__(self, root: pathlib.Path) -> None:
        """Initializes the store. The folder is made on first save."""
        self._root = root

    def folder(self, compiler_version: str) -> pathlib.Path:
        """Returns where one compiler version's work is kept."""
        return self._root / compiler_version

    def extracted(self, compiler_version: str) -> list[extraction.Compiled]:
        """Returns every saved reading of that version, oldest first."""
        return _read(
            self.folder(compiler_version) / _EXTRACTED, extraction.Compiled
        )

    def save_extracted(self, compiled: extraction.Compiled) -> None:
        """Appends one reading and flushes it to disk."""
        _append(self.folder(compiled.compiler_version) / _EXTRACTED, compiled)

    def links(self, compiler_version: str) -> list[extraction.Link]:
        """Returns every saved link answer of that version, oldest first."""
        return _read(self.folder(compiler_version) / _LINKS, extraction.Link)

    def save_link(self, link: extraction.Link) -> None:
        """Appends one link answer and flushes it to disk."""
        _append(self.folder(link.compiler_version) / _LINKS, link)
