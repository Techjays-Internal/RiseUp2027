"""CLI entrypoint for the Context-Aware DevOps Agent.

Usage (from agent-forge/, via run.sh which sets up the venv + env):
    ./devops-agent/run.sh
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from graph import run  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    print("Context-Aware DevOps Agent — scanning this project...")
    final_state = run(ROOT)
    return 0 if not final_state.get("quit") else 1


if __name__ == "__main__":
    sys.exit(main())
