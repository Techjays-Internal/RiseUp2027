"""Pre-commit check: refuse to commit real environment files (.env, .env.local, ...).

Template files such as ``.env.example`` are allowed. Usage: ``check_no_env.py FILE...``
"""

from __future__ import annotations

import sys
from pathlib import PurePath

ALLOWED_SUFFIXES = (".example", ".sample", ".template")


def is_forbidden(path: str) -> bool:
    name = PurePath(path).name
    if not (name == ".env" or name.startswith(".env.")):
        return False
    return not name.endswith(ALLOWED_SUFFIXES)


def main(argv: list[str] | None = None) -> int:
    files = sys.argv[1:] if argv is None else argv
    bad = [f for f in files if is_forbidden(f)]
    for f in bad:
        print(f"refusing to commit environment file: {f} (keep secrets in an untracked .env)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
