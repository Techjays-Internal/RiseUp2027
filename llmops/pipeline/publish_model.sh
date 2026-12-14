#!/usr/bin/env bash
# Release gate + publish the fine-tuned GGUF into the LLM stack's model image context.
# Thin wrapper: all logic (gate checks, PASS/FAIL table, model card, optional registry push) is in
# publish_model.py; see its --help and docs/LLMOPS-OPERATIONS.md.
#   ./publish_model.sh qwen2.5-1.5b --gate-only
#   ./publish_model.sh qwen2.5-1.5b [--dest DIR] [--compare-registry] [--push-registry [--execute]]
set -euo pipefail
cd "$(dirname "$0")"
PY="${PY:-$HOME/.cache/infra-pilot/llmops-venv/bin/python}"
exec "$PY" publish_model.py "$@"
