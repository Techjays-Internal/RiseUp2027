#!/usr/bin/env bash
# Single entry point for Week 2 Thursday: evaluate, load-test, cost, tables.
# Prereq: ./serving/scripts/up.sh has been run and healthcheck.sh passes.
set -euo pipefail
cd "$(dirname "$0")/.."   # repo root
source finetuning/.venv/bin/activate

echo "== Step 1/4: base vs fine-tuned vs hosted accuracy =="
python finetuning/evaluate.py

echo ""
echo "== Step 2/4: load test =="
# bos-base-qwen is Ollama-fast (~0.18s p50) so a bigger stated load is cheap.
# bos-finetuned-finance-v1 is an unoptimized CPU transformers wrapper
# (~10-11s p50 -- see DECISIONS.md/WRITEUP.md), so its stated load is
# smaller to fit a same-day deadline; still a real measured number, not
# invented, just explicitly a smaller load.
python benchmark/load_test.py --model bos-base-qwen --concurrency 4 --n-requests 40
python benchmark/load_test.py --model bos-finetuned-finance-v1 --concurrency 4 --n-requests 16

echo ""
echo "== Step 3/4: cost per request =="
python benchmark/cost_model.py

echo ""
echo "== Step 4/4: combined tables =="
python benchmark/make_tables.py

echo ""
echo "Done. See evidence/benchmark_summary.md, evidence/eval_table.md, evidence/cost_table.md"
