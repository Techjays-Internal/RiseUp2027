"""Stable identifiers.

Endpoint IDs come from the code location (file path + symbol path + call kind), never line
numbers, so routine edits keep the ID. Source: LLD "Endpoint IDs, naming and manifest".
"""

from __future__ import annotations

import hashlib
from pathlib import PurePosixPath


def _normalise_path(file_path: str) -> str:
    posix = file_path.replace("\\", "/")
    while posix.startswith("./"):
        posix = posix[2:]
    return str(PurePosixPath(posix))


def endpoint_id(
    repo_id: str, file_path: str, symbol_path: str, call_kind: str, *, extend: bool = False
) -> str:
    """Return ``ep_`` + 6 hex chars of sha256(repo|file|symbol|kind); ``extend`` gives 8.

    Raises ``ValueError`` if any part is empty.
    """
    parts = {
        "repo_id": repo_id,
        "file_path": file_path,
        "symbol_path": symbol_path,
        "call_kind": call_kind,
    }
    for name, value in parts.items():
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"endpoint_id: {name} must be a non-empty string")
    key = "|".join([repo_id, _normalise_path(file_path), symbol_path, call_kind])
    digest = hashlib.sha256(key.encode("utf-8")).hexdigest()
    return "ep_" + digest[: 8 if extend else 6]
