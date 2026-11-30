#!/usr/bin/env bash
# Context-Aware DevOps Agent — W1 DevOps deliverable ("context-aware
# infrastructure delivery"). The agent IS Claude Code itself, invoked
# headlessly: this script calls `claude -p` with a prompt that makes it
# explore THIS repo and report what DevOps pieces are missing or suggested
# — grounded in what it actually finds, not generic checklist advice.
#
# Read-only / advisory: restricted to read-only tools, so it audits without
# ever editing the project. Run it any time the project changes; re-running
# is what makes it "context-aware" rather than a one-shot report.
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."  # always run from agent-forge/ root

OUT="devops-agent/report.md"

PROMPT='You are auditing the DevOps / infrastructure-delivery setup of the
project in this directory, for an internal AI bootcamp submission. Explore
the actual repository (Dockerfiles, docker-compose.yml, .dockerignore,
.gitignore, any CI config, backend/ and frontend/ source and tests, READMEs)
before writing anything — every line of your report must be grounded in
something you actually found or did not find in THIS repo, not generic
DevOps advice that would apply to any project.

Produce a report, one line per concern, each tagged PRESENT / PARTIAL /
MISSING, with a one-sentence reason citing the specific file or behavior you
observed, and (if not PRESENT) a one-sentence concrete recommendation sized
to this project (not enterprise boilerplate it does not need). Cover at
least: containerization, one-command orchestration, build-context hygiene,
secrets handling, CI/CD (automated test/build on push), health checks,
restart policy / resource limits, logging or observability, database
backup/reproducibility strategy, dev/prod environment parity, and dependency
pinning. Add any other concern specific to this repo that is not in that
list.

End with a short prioritized list: the 3 highest-value gaps to close next,
and why those three over the rest.'

echo "Running Context-Aware DevOps Agent (claude -p) against $(pwd) ..." >&2

claude -p "$PROMPT" \
  --allowedTools "Read" "Glob" "Grep" "Bash(ls *)" "Bash(cat *)" "Bash(find *)" "Bash(git *)" "Bash(wc *)" \
  --permission-prompts none \
  --output-format text \
  | tee "$OUT"

echo >&2
echo "Report written to $OUT" >&2
