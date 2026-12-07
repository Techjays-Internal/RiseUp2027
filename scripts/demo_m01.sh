#!/usr/bin/env bash
# make demo-M01: the three example agents against the offline mock model server, spans to
# a file exporter, then a summary and the overhead benchmark (docs/plan/M01-capture-sdk.md).
set -euo pipefail
cd "$(dirname "$0")/.."

# M01's examples and tests need the instrumentor extras and sdk dev deps (DECISIONS M01-D1).
uv sync --all-packages --all-extras --inexact --quiet

out=$(mktemp -d "${TMPDIR:-/tmp}/telltale-demo-m01.XXXXXX")
trap 'rm -rf "${out:?}"' EXIT

for ex in langgraph_agent custom_loop_agent raw_openai_agent; do
  TELLTALE__SDK__EXPORTER=file TELLTALE__SDK__EXPORT_PATH="$out/$ex.jsonl" \
    uv run python "sdk/examples/$ex.py" >"$out/$ex.out"
done

uv run python sdk/examples/demo_report.py \
  "$out/langgraph_agent.jsonl" "$out/custom_loop_agent.jsonl" "$out/raw_openai_agent.jsonl"
uv run python sdk/bench/overhead.py --calls 200 | grep '^overhead p95'
