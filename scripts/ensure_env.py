"""Make sure ./.env exists and has a proxy master key (used by `make up`).

Creates .env from .env.example when missing, and fills TELLTALE__PROXY__MASTER_KEY with a
random local key when empty. .env is gitignored; the key never leaves this machine.
"""

from __future__ import annotations

import re
import secrets
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
KEY = "TELLTALE__PROXY__MASTER_KEY"


def main() -> int:
    env = ROOT / ".env"
    if not env.exists():
        shutil.copy(ROOT / ".env.example", env)
        print("created .env from .env.example")
    text = env.read_text()
    match = re.search(rf"^{KEY}=(.*)$", text, re.M)
    if match and match.group(1).strip():
        return 0
    value = "sk-local-" + secrets.token_hex(16)
    if match:
        text = text[: match.start()] + f"{KEY}={value}" + text[match.end() :]
    else:
        text += f"\n{KEY}={value}\n"
    env.write_text(text)
    print(f"generated a local {KEY} in .env")
    return 0


if __name__ == "__main__":
    sys.exit(main())
