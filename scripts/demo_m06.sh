#!/usr/bin/env bash
# make demo-M06: the decision-model sensors (prompt injection, test tampering, self-admitted
# error) on their fixtures with the real decision service started in-process, then with the
# service down (docs/plan/M06-model-sensors.md "Module demo"). Uses the trained model in
# models/artifacts when present, M05's rules otherwise.
set -euo pipefail
cd "$(dirname "$0")/.."

# structlog writes to stdout: hide the expected model-load and fallback log lines.
uv run python -m telltale_sensors.model_sensors.demo --repo-root . \
  | grep -v -E '\] (model_loaded|decide_fallback) '
