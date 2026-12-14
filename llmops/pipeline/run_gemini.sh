#!/usr/bin/env bash
# Score Gemini 3.8 Flash (Google Gemini API) with the same prompt and test sets as the Bedrock models.
# The API key is read from GCP Secret Manager straight into the process environment: never printed or written to disk.
#   GEMINI_SECRET_PROJECT=<gcp-project-id> ./run_gemini.sh        (needs `gcloud auth login` and Secret Accessor)
# Or export GEMINI_API_KEY yourself (e.g. from a git-ignored .env) and run it without GEMINI_SECRET_PROJECT.
set -euo pipefail
cd "$(dirname "$0")"
PY="${PY:-${LLMOPS_VENV:-$HOME/.cache/infra-pilot/llmops-venv}/bin/python}"
MODEL="${GEMINI_MODEL:-gemini-3.8-flash}"
if [ -z "${GEMINI_API_KEY:-}" ]; then
  : "${GEMINI_SECRET_PROJECT:?set GEMINI_SECRET_PROJECT (GCP project holding the secret) or export GEMINI_API_KEY}"
  GEMINI_API_KEY="$(gcloud secrets versions access latest --secret="${GEMINI_SECRET:-gemini-api-key}" \
    --project="$GEMINI_SECRET_PROJECT" | tr -d '[:space:]')"
  export GEMINI_API_KEY
fi
for split in test fiqa; do
  echo "== $(date '+%I:%M %p') $MODEL $split 0-shot"
  # thinking level "low" (gemini-3.8-flash rejects "minimal", HTTP 400). max 2048 tokens: the limit covers thinking AND the
  # answer, and at 512 about 5% of items ran out mid-answer (counted invalid); thinking tokens are billed and recorded.
  "$PY" score.py --backend gemini --model "$MODEL" --name "$MODEL" --api-key-env GEMINI_API_KEY \
    --thinking-level low --max-tokens 2048 --split "$split" --concurrency 4
done
echo "== $(date '+%I:%M %p') done"
