#!/usr/bin/env bash
# make demo-D01: the stage demo end to end on the real server in replay mode (launch page →
# Instrument → Sensor monitor, plus BMAD) with the presentation assets written to
# docs/demo/assets/ (docs/plan/D01-demo-experience.md "Module demo").
set -euo pipefail
exec "$(dirname "$0")/demo_assets.sh" "$@"
