#!/usr/bin/env bash
# Context-Aware DevOps Agent — interactive variant. Same exploration as
# audit.sh, but drops you into a live Claude Code session afterward instead
# of printing a report and exiting: it presents findings, then asks which
# gaps you want it to act on, and you can keep talking to it from there
# (drill into one finding, ask it to just fix something, change scope).
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."  # always run from agent-forge/ root

PROMPT='You are auditing the DevOps / infrastructure-delivery setup of the
project in this directory, for an internal AI bootcamp submission. Explore
the actual repository (Dockerfiles, docker-compose.yml, .dockerignore,
.gitignore, any CI config, backend/ and frontend/ source and tests, READMEs)
before writing anything — every finding must be grounded in something you
actually found or did not find in THIS repo, not generic DevOps advice.

Report findings the same way as before: one line per concern, tagged
PRESENT / PARTIAL / MISSING, with the specific evidence and a concrete
recommendation if not PRESENT. Cover containerization, one-command
orchestration, build-context hygiene, secrets handling, CI/CD, health
checks, restart policy, logging/observability, DB reproducibility/backup,
dev/prod parity, dependency pinning, plus anything else specific to this
repo.

Then — this is the important part — do NOT just stop after the report.
Ask me directly which of the findings I want you to act on now (fix,
explain further, or skip), one at a time if there are several, rather than
assuming priority yourself. Wait for my answer before changing anything.
This is a live conversation, not a one-shot report.'

echo "Starting interactive Context-Aware DevOps Agent session..." >&2
echo "(It will explore the repo, report findings, then ask what you want it to do.)" >&2
echo >&2

exec claude --allowedTools "Read" "Glob" "Grep" "Bash(ls *)" "Bash(cat *)" "Bash(find *)" "Bash(git *)" "Bash(wc *)" "Edit" "Write" "Bash" \
  "$PROMPT"
