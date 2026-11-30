"""Safe, mechanical fixes — only for checks marked auto_fixable in checks.py.
Everything else routes through llm.draft_fix() and is shown to the user as
guidance to apply themselves, never written automatically — a multi-file or
judgment-heavy change isn't safe to apply unattended.
"""

import subprocess
from pathlib import Path

CI_WORKFLOW = """name: CI

on:
  push:
  pull_request:

jobs:
  backend:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - run: pip install -r backend/requirements.txt
        working-directory: .
      - run: python -m pytest tests/ -q
        working-directory: backend
      - run: python -m evals.run_evals
        working-directory: backend

  frontend:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-node@v4
        with:
          node-version: "20"
      - run: npm ci
        working-directory: frontend
      - run: npm run build
        working-directory: frontend
"""


def apply(check_id: str, root: Path) -> str:
    if check_id == "git_repo":
        subprocess.run(["git", "init"], cwd=root, check=True, capture_output=True)
        return "Ran `git init`. Nothing staged or committed — that's still your call."

    if check_id == "ci":
        workflows_dir = root / ".github" / "workflows"
        workflows_dir.mkdir(parents=True, exist_ok=True)
        path = workflows_dir / "ci.yml"
        path.write_text(CI_WORKFLOW)
        return f"Wrote {path.relative_to(root)} (runs pytest + evals + frontend build, no API key needed)."

    if check_id == "experiment_tracking":
        history = root / "backend" / "evals" / "history.jsonl"
        history.touch(exist_ok=True)
        return (
            f"Created {history.relative_to(root)}. "
            "backend/evals/run_evals.py now appends one line per run (timestamp, mode, "
            "pass rate, failed cases) automatically — run evals once to populate it."
        )

    if check_id == "env_parity":
        (root / ".python-version").write_text("3.12\n")
        (root / "frontend" / ".nvmrc").write_text("20\n")
        return "Wrote .python-version (3.12) and frontend/.nvmrc (20), matching the Dockerfiles."

    raise ValueError(f"no mechanical fix registered for {check_id!r}")
