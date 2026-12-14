#!/usr/bin/env bash
# eval-swap.sh: the full triage model-swap matrix in one go (EVALS.md §4.9).
#
#   SWAP_AWS_ACCOUNT=<12-digit sandbox account> scripts/eval-swap.sh evals/results/triage-swap-<date>-v4
#
# Rows: Opus, Sonnet, Haiku (Claude Code CLI on the subscription), the Opus no-tools and no-evidence ablations, the
# weakened Haiku, and Bedrock models (default qwen3-32b; SWAP_BEDROCK_MODELS="qwen3-32b nova-pro")
# through a local LiteLLM proxy on 127.0.0.1. k=3 (SWAP_K), judged as in §4.9.
#
# AWS: profile `default` only, Bedrock invoke only. The script refuses to start unless
# `aws sts get-caller-identity --profile default` returns SWAP_AWS_ACCOUNT, and refuses the
# any AWS_PROFILE other than default (INFRA_PILOT_DENY_PROFILES names extra profiles, such as an
# organisation's parent account, that are refused by name) and credentials in the environment. The proxy's key is
# generated for the run, kept in the environment only, and the proxy is stopped on exit.
# SWAP_BEDROCK_MODELS="" runs the Claude rows only (no AWS call at all).
set -euo pipefail

OUT="${1:?usage: scripts/eval-swap.sh <evals/results/triage-swap-...-vN>}"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
K="${SWAP_K:-3}"
BEDROCK="${SWAP_BEDROCK_MODELS-qwen3-32b}"
VENV="${SWAP_LITELLM_VENV:-$HOME/.cache/infra-pilot/litellm-venv}"
PORT="${SWAP_PROXY_PORT:-4011}"
REGION="${SWAP_BEDROCK_REGION:-us-east-1}"
LOGS="${SWAP_LOG_DIR:-$ROOT/.infra-pilot/eval-swap}"
clock() { date +'%-I:%M %p'; }
die() { echo "eval-swap: $*" >&2; exit 1; }

cd "$ROOT"
mkdir -p "$LOGS"
go build -o "$LOGS/infra-pilot" ./cmd/infra-pilot
IP="$LOGS/infra-pilot"

proxy_pid=""
cleanup() { [ -n "$proxy_pid" ] && kill "$proxy_pid" 2>/dev/null || true; }
trap cleanup EXIT

bedrock_models=""
if [ -n "$BEDROCK" ]; then
  : "${SWAP_AWS_ACCOUNT:?set SWAP_AWS_ACCOUNT to the sandbox account id (or SWAP_BEDROCK_MODELS= for Claude rows only)}"
  prof="${AWS_PROFILE:-default}"
  case " infra-pilot $(printf '%s' "${INFRA_PILOT_DENY_PROFILES:-}" | tr ',' ' ') " in
    *" $prof "*) die "AWS_PROFILE=$prof is refused: use default" ;;
  esac
  [ "$prof" = default ] || die "AWS_PROFILE=$prof is not allowed: use default"
  [ -z "${AWS_ACCESS_KEY_ID:-}${AWS_SESSION_TOKEN:-}" ] || die "credentials in the environment: unset them, the profile default is used"
  acct="$(aws sts get-caller-identity --profile default --query Account --output text 2>/dev/null)" || die "aws sts get-caller-identity --profile default failed (session expired? run: aws login)"
  [ "$acct" = "$SWAP_AWS_ACCOUNT" ] || die "profile default is account $acct, not SWAP_AWS_ACCOUNT: refusing"
  # Same LiteLLM as the gateway image (stacks/llm-gateway-demo/gateway/requirements.lock.txt), and the
  # boto3/botocore versions from that lock; [crt] adds awscrt for `aws login` credentials.
  litellm_ver="$(sed -n 's/^litellm==\([0-9.]*\).*/\1/p' stacks/llm-gateway-demo/gateway/requirements.lock.txt)"
  boto_ver="$(sed -n 's/^botocore==\([0-9.]*\).*/\1/p' stacks/llm-gateway-demo/gateway/requirements.lock.txt)"
  [ -n "$litellm_ver" ] && [ -n "$boto_ver" ] || die "cannot read the litellm/botocore pins from the gateway lock file"
  if [ "$("$VENV/bin/python" -c 'import importlib.metadata as m; print(m.version("litellm"))' 2>/dev/null)" != "$litellm_ver" ]; then
    if [ -e "$VENV" ] && [ ! -f "$VENV/pyvenv.cfg" ]; then die "$VENV exists and is not a Python venv: refusing to replace it"; fi
    python3 -m venv --clear "$VENV" && "$VENV/bin/pip" install -q --disable-pip-version-check \
      "litellm[proxy]==$litellm_ver" "botocore[crt]==$boto_ver" "boto3==$boto_ver"
  fi
  cfg="$LOGS/litellm.yaml"
  { echo "model_list:"
    for m in $BEDROCK; do
      case "$m" in
        qwen3-32b) id="qwen.qwen3-32b-v1:0" ;;
        nova-pro)  id="amazon.nova-pro-v1:0" ;;
        *) die "unknown Bedrock model $m (qwen3-32b | nova-pro)" ;;
      esac
      echo "  - model_name: $m"
      echo "    litellm_params: {model: bedrock/converse/$id, aws_region_name: $REGION}"
    done
    echo "litellm_settings:"
    echo "  drop_params: true   # Nova rejects reasoning_effort"
  } > "$cfg"
  LITELLM_MASTER_KEY="sk-$(python3 -c 'import secrets; print(secrets.token_hex(24))')"
  export LITELLM_MASTER_KEY
  env -u AWS_ACCESS_KEY_ID -u AWS_SECRET_ACCESS_KEY -u AWS_SESSION_TOKEN AWS_PROFILE=default AWS_REGION="$REGION" \
    "$VENV/bin/litellm" --config "$cfg" --host 127.0.0.1 --port "$PORT" > "$LOGS/proxy.log" 2>&1 &
  proxy_pid=$!
  for _ in $(seq 1 90); do curl -s -m 2 "http://127.0.0.1:$PORT/health/liveliness" >/dev/null && break; sleep 2; done
  curl -s -m 2 "http://127.0.0.1:$PORT/health/liveliness" >/dev/null || die "LiteLLM proxy did not start (see $LOGS/proxy.log)"
  for m in $BEDROCK; do
    bedrock_models="${bedrock_models:+$bedrock_models,}openai-compatible:$m@http://127.0.0.1:$PORT/v1#LITELLM_MASTER_KEY"
  done
fi

echo "$(clock) start: Claude rows (Opus, Sonnet, Haiku, Opus no-tools, Opus no-evidence, weakened Haiku), k=$K -> $OUT"
"$IP" eval --offline --suite triage --models claude-opus-5-5,claude-sonnet-5-5,claude-haiku-5-5 \
  --swap-no-tools --swap-no-evidence --swap-weaken --k "$K" --workers 3 --out "$OUT" > "$LOGS/claude.log" 2>&1 &
claude_pid=$!
bedrock_pid=""
if [ -n "$bedrock_models" ]; then
  echo "$(clock) start: Bedrock rows ($BEDROCK), k=$K"
  "$IP" eval --offline --suite triage --models "$bedrock_models" --calibration "" \
    --k "$K" --workers 3 --out "$OUT" > "$LOGS/bedrock.log" 2>&1 &
  bedrock_pid=$!
fi
rc=0
wait "$claude_pid" || rc=$?
[ -z "$bedrock_pid" ] || wait "$bedrock_pid" || rc=$?
echo "$(clock) runs finished (exit $rc); logs in $LOGS"
"$IP" eval --swap-report "$OUT"
