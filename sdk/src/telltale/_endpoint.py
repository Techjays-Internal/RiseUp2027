"""Endpoint tagger (M01-T05).

For auto-instrumented spans, walk the stack to the first frame inside the target repo
(skipping site-packages, virtualenvs, the standard library and Telltale itself) and map its
``(file, symbol)`` to a manifest endpoint. No match → ``unfitted`` plus the frame.

Classification of files and the code-object → endpoint lookup are cached, so a warm lookup
is a few dictionary hits per frame.
"""

from __future__ import annotations

import json
import os
import sys
import sysconfig
from pathlib import Path
from types import CodeType, FrameType

from telltale_core.manifest import Manifest

_SDK_DIR = str(Path(__file__).resolve().parent) + os.sep
_LIB_MARKERS = (
    f"{os.sep}site-packages{os.sep}",
    f"{os.sep}dist-packages{os.sep}",
    f"{os.sep}.venv{os.sep}",
    f"{os.sep}venv{os.sep}",
)
_STDLIB = {
    str(Path(p).resolve()) + os.sep
    for key in ("stdlib", "platstdlib")
    if (p := sysconfig.get_paths().get(key))
}

Frame = tuple[str, str, int]  # (relative file, function qualname, line)
_SKIP: tuple[str, str, str | None] = ("", "", None)  # cache marker for non-repo code


def _norm(file: str) -> str:
    posix = file.replace("\\", "/")
    while posix.startswith("./"):
        posix = posix[2:]
    return posix


class EndpointTagger:
    def __init__(self, repo_root: str | Path, manifest: Manifest | None) -> None:
        self.root = str(Path(repo_root).resolve()) + os.sep
        self._by_location: dict[tuple[str, str], str] = {}
        self._kinds: dict[str, tuple[str | None, str | None]] = {}
        if manifest is not None:
            for ep in manifest.endpoints:
                self._kinds[ep.id] = (ep.kind.value, ep.position.value)
                if ep.location is not None:
                    key = (_norm(ep.location.file), ep.location.symbol)
                    self._by_location[key] = ep.id
        self._file_cache: dict[str, str | None] = {}  # co_filename -> repo-relative or None
        self._code_cache: dict[CodeType, tuple[str, str, str | None]] = {}  # incl. _SKIP

    # --- manifest queries -------------------------------------------------------------
    def kind_of(self, endpoint_id: str) -> tuple[str | None, str | None]:
        return self._kinds.get(endpoint_id, (None, None))

    def known(self, endpoint_id: str) -> bool:
        return endpoint_id in self._kinds

    # --- stack walk -------------------------------------------------------------------
    def _relative(self, filename: str) -> str | None:
        cached = self._file_cache.get(filename, False)
        if cached is not False:
            return cached  # type: ignore[return-value]
        rel: str | None = None
        if not filename.startswith("<"):
            path = os.path.realpath(filename)
            inside = path.startswith(self.root)
            if (
                inside
                and not path.startswith(_SDK_DIR)
                and not any(m in path[len(self.root) - 1 :] for m in _LIB_MARKERS)
                and not any(path.startswith(s) for s in _STDLIB)
            ):
                rel = path[len(self.root) :].replace(os.sep, "/")
        self._file_cache[filename] = rel
        return rel

    def lookup(self, frame: FrameType | None = None) -> tuple[str, Frame | None]:
        """Return ``(endpoint_id or 'unfitted', frame)`` for the current call stack."""
        f = frame if frame is not None else sys._getframe(1)
        cache = self._code_cache
        while f is not None:
            code = f.f_code
            hit = cache.get(code)
            if hit is None:
                rel = self._relative(code.co_filename)
                if rel is None:
                    cache[code] = _SKIP  # library / outside-repo code: one dict hit next time
                    f = f.f_back
                    continue
                qual = code.co_qualname
                ep = self._by_location.get((rel, qual)) or self._by_location.get(
                    (rel, code.co_name)
                )
                hit = (rel, qual, ep)
                cache[code] = hit
            elif hit is _SKIP:
                f = f.f_back
                continue
            rel, qual, ep = hit
            return (ep or "unfitted"), (rel, qual, f.f_lineno)
        return "unfitted", None


def frame_json(frame: Frame) -> str:
    return json.dumps({"file": frame[0], "function": frame[1], "line": frame[2]})
