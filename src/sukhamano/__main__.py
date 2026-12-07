"""`uv run python -m sukhamano <command>`: see cli.py (ask, eval, qa, raw, week)."""

import sys

from .cli import main

sys.exit(main(sys.argv[1:]))
