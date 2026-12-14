#!/usr/bin/env python
"""Shim: ``uv run python bridges/claude_code/run_headless.py "<task>" [...]``.

The runner lives in ``telltale_claude_code.run_headless`` (importable by M12 scenarios and
M13 jobs); this file keeps the path named in the plan (M11-T05).
"""

import sys

from telltale_claude_code.run_headless import main

if __name__ == "__main__":
    sys.exit(main())
