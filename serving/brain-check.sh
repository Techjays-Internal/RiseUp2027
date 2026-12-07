#!/usr/bin/env bash
# Proves the gateway does what the Brain needs, with a Brain-style key, and that the key's limits hold
# on every route. On the GPU host (`make brain-check`) the key allows only "ft"; locally
# (`make local-check`, no GPU) it allows only "gemini". Either way:
#   1. Gemini-format call (what the Brain speaks today) to the allowed model   -> 200
#   2. Gemini-format call to a model outside the key's allowlist               -> refused
#   3. OpenAI-format call to a model outside the allowlist                     -> refused
#   4. more calls in a minute than the key's requests/minute                   -> some 429s
set -uo pipefail
cd "$(dirname "$0")/.."
KEY=$(cat "${KEY_FILE:-/opt/w2/state/key-brain}"); G=${GATEWAY:-http://127.0.0.1:4000}
ALLOWED=${ALLOWED:-ft}; DENIED=${DENIED:-gemini}; CALLS=${CALLS:-75}; RPM=${RPM:-60}
mkdir -p results/serving; out=results/serving/brain-check-${WHERE:-host}-$(date -u +%Y%m%dT%H%M%SZ).txt
tmp=$(mktemp)
body='{"contents":[{"role":"user","parts":[{"text":"I am still waiting on my card?"}]}],"generationConfig":{"maxOutputTokens":16,"temperature":0}}'
code() { curl -s -o "$tmp" -w '%{http_code}' "$@"; }
{
  echo "# brain-check ${WHERE:-host} $(date -u +%FT%TZ)  key allows: $ALLOWED  rpm limit: $RPM"
  c=$(code -H "Authorization: Bearer $KEY" -H 'Content-Type: application/json' -d "$body" "$G/v1beta/models/$ALLOWED:generateContent")
  echo "1 gemini-format $ALLOWED (allowed): $c  $(head -c 300 "$tmp" | tr '\n' ' ')"
  c=$(code -H "Authorization: Bearer $KEY" -H 'Content-Type: application/json' -d "$body" "$G/v1beta/models/$DENIED:generateContent")
  echo "2 gemini-format $DENIED (not allowed): $c  $(head -c 200 "$tmp" | tr '\n' ' ')"
  c=$(code -H "Authorization: Bearer $KEY" -H 'Content-Type: application/json' \
       -d "{\"model\":\"$DENIED\",\"messages\":[{\"role\":\"user\",\"content\":\"hi\"}],\"max_tokens\":4}" "$G/v1/chat/completions")
  echo "3 openai-format $DENIED (not allowed): $c  $(head -c 200 "$tmp" | tr '\n' ' ')"
  declare -A n
  for i in $(seq 1 "$CALLS"); do
    c=$(code -H "Authorization: Bearer $KEY" -H 'Content-Type: application/json' \
         -d "{\"model\":\"$ALLOWED\",\"messages\":[{\"role\":\"user\",\"content\":\"card arrival\"}],\"max_tokens\":2}" "$G/v1/chat/completions")
    n[$c]=$(( ${n[$c]:-0} + 1 ))
    [ "$c" = 429 ] && last429=$(head -c 200 "$tmp" | tr '\n' ' ')
  done
  echo "4 $CALLS calls on a $RPM rpm key: $(for k in "${!n[@]}"; do printf '%s x%s  ' "$k" "${n[$k]}"; done)"
  echo "  first 429 body: ${last429:-none}"
} | tee "$out"
rm -f "$tmp"
grep -q '^2 .*(not allowed): 200' "$out" && { echo "FAIL: allowlist bypassed on the generateContent route" | tee -a "$out"; exit 1; }
grep -q '^3 .*(not allowed): 200' "$out" && { echo "FAIL: allowlist bypassed on chat/completions" | tee -a "$out"; exit 1; }
grep -q '^4 .*429' "$out" || { echo "FAIL: rate limit did not trigger" | tee -a "$out"; exit 1; }
echo PASS | tee -a "$out"
