#!/usr/bin/env bash
# Serve one GGUF model with llama.cpp and score it on the test and FiQA sets, then stop the server.
#   ./score_local.sh <model.gguf> <result-name> [thinking-off: yes|no]
set -euo pipefail
cd "$(dirname "$0")"
gguf="$1"; name="$2"; thinking_off="${3:-no}"
PY="${PY:-${LLMOPS_VENV:-$HOME/.cache/infra-pilot/llmops-venv}/bin/python}"
extra='{}'
[ "$thinking_off" = yes ] && extra='{"chat_template_kwargs":{"enable_thinking":false}}'
./serve_gguf.sh "$gguf" 8080 > "../work/serve-$name.log" 2>&1 &
server=$!
trap 'kill $server 2>/dev/null; wait $server 2>/dev/null || true' EXIT
ready=no
for _ in $(seq 1 120); do curl -sf http://127.0.0.1:8080/health >/dev/null && { ready=yes; break; }; sleep 1; done
[ "$ready" = yes ] || { echo "llama-server did not become healthy in 120 s; see work/serve-$name.log" >&2; exit 1; }
for split in test fiqa; do
  "$PY" score.py --backend openai --model local --name "$name" --split "$split" --extra-body "$extra"
done
