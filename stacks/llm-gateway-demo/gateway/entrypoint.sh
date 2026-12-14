#!/bin/sh
# Selects the primary route for the "finance" model alias from ONE env var:
#   LLM_PRIMARY_ROUTE=local   -> llama.cpp model service (default)
#   LLM_PRIMARY_ROUTE=hosted  -> any OpenAI-compatible hosted endpoint (HOSTED_*)
# litellm-config.yaml reads the PRIMARY_* values via os.environ/... references.
set -eu

if [ -z "${LITELLM_MASTER_KEY:-}" ]; then
  echo "ERROR: LITELLM_MASTER_KEY is not set. The gateway is public and LiteLLM refuses to start without a client key." >&2
  echo "       Generate one with: echo \"sk-\$(openssl rand -hex 32)\" and supply it via env / secret store." >&2
  exit 78
fi
if [ -z "${LOCAL_API_KEY:-}" ]; then
  echo "ERROR: LOCAL_API_KEY is not set. The model server requires its API key (LLAMA_API_KEY on the model service)." >&2
  echo "       Supply the same generated value to both services via env / secret store." >&2
  exit 78
fi

: "${LOCAL_API_BASE:=http://model:8080/v1}"
: "${LOCAL_MODEL:=openai/qwen-finance-ft}"
: "${AWS_REGION:=us-east-1}"
# Placeholders keep the optional hosted route loadable when it is not configured.
: "${HOSTED_API_BASE:=http://hosted-route-not-configured.invalid/v1}"
: "${HOSTED_MODEL:=openai/hosted-model-not-configured}"
: "${HOSTED_API_KEY:=not-configured}"
export AWS_REGION LOCAL_API_BASE LOCAL_MODEL LOCAL_API_KEY HOSTED_API_BASE HOSTED_MODEL HOSTED_API_KEY

case "${LLM_PRIMARY_ROUTE:-local}" in
  local)
    PRIMARY_MODEL="$LOCAL_MODEL"; PRIMARY_API_BASE="$LOCAL_API_BASE"; PRIMARY_API_KEY="$LOCAL_API_KEY" ;;
  hosted)
    case "$HOSTED_API_BASE" in *not-configured*)
      echo "WARN: LLM_PRIMARY_ROUTE=hosted but HOSTED_API_BASE is not set; requests will fall back to finance-local" >&2 ;;
    esac
    PRIMARY_MODEL="$HOSTED_MODEL"; PRIMARY_API_BASE="$HOSTED_API_BASE"; PRIMARY_API_KEY="$HOSTED_API_KEY" ;;
  *)
    echo "ERROR: LLM_PRIMARY_ROUTE must be 'local' or 'hosted' (got '${LLM_PRIMARY_ROUTE}')" >&2; exit 64 ;;
esac
export PRIMARY_MODEL PRIMARY_API_BASE PRIMARY_API_KEY

echo "gateway: LLM_PRIMARY_ROUTE=${LLM_PRIMARY_ROUTE:-local} primary_model=${PRIMARY_MODEL} primary_api_base=${PRIMARY_API_BASE}"
exec litellm --config "${LITELLM_CONFIG:-/app/config/litellm-config.yaml}" --host 0.0.0.0 --port "${PORT:-4000}" "$@"
