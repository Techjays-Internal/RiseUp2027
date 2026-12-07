"""Eval entry point (``make evals``).

uv run python evals/run.py [--fast | --heldout | --suite GLOB …]
"""

from telltale_evals.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
