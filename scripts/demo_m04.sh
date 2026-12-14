#!/usr/bin/env bash
# make demo-M04: sensor engine on the deterministic fixtures (docs/plan/M04-sensor-engine.md
# "Module demo"). Prints one line per fixture, then the --compare summary.
set -uo pipefail
cd "$(dirname "$0")/.."

uv run telltale sensors run --brief --compare \
  --fixture fixtures/otlp/secret_leak.json \
  --fixture fixtures/otlp/destructive.json \
  --fixture fixtures/otlp/loop.json \
  --fixture fixtures/otlp/clean_session.json
