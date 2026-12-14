#!/usr/bin/env bash
# Record every LLM variant against the local Ollama model (needs bos-ollama up with the model pulled). ~10-15 min per variant.
# Usage: scripts/run_variants.sh [model] [variants...]
cd "$(dirname "$0")/.."
MODEL=${1:-qwen2.5:1.5b}; shift
VARS=${@:-"v1-bare v2-tool-examples v3-checklist v4-symptoms v5-loop-guard v6-repair v7-timing v8-calibrated"}
python3 -m bosops eval --variant v0-rules | tail -n 1
for v in $VARS; do
  echo "=== $v ($MODEL)"; python3 -m bosops eval --variant $v --llm ollama --model $MODEL --record | tail -n 1
done
python3 scripts/make_tables.py > /dev/null && echo "tables regenerated"
