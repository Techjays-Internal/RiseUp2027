#!/usr/bin/env bash
# Serve a GGUF model locally with llama.cpp (OpenAI-compatible API on :8080) for scoring.
# Gentle settings: 4 threads, 4 parallel slots, lower priority. Stop with Ctrl-C or `kill`.
#   ./serve_gguf.sh ../work/gguf/qwen2.5-1.5b-q4_k_m.gguf
set -euo pipefail
model="${1:?usage: serve_gguf.sh <model.gguf> [port]}"
port="${2:-8080}"
exec nice -n 10 llama-server -m "$model" --port "$port" --host 127.0.0.1 \
  --threads 4 --parallel 4 --ctx-size 4096 --jinja --alias local --no-webui
