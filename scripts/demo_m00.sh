#!/usr/bin/env bash
# make demo-M00: foundation checks (see docs/plan/M00-foundation.md "Module demo").
set -uo pipefail
cd "$(dirname "$0")/.."

step() { printf '%-20s ' "$1"; }
fail() { echo "FAILED"; echo "$2" | tail -20; exit 1; }

step "uv sync ..........."
out=$(uv sync --locked 2>&1) && echo "ok" || fail sync "$out"

step "lint .............."
out=$(make -s lint 2>&1) && echo "ok" || fail lint "$out"

step "tests (core) ......"
out=$(uv run python scripts/test_module.py M00 -q 2>&1)
code=$?
summary=$(echo "$out" | grep -Eo '[0-9]+ passed[^=]*' | tail -1)
[ $code -eq 0 ] && echo "${summary:-ok}" || fail tests "$out"

step "schemas exported .."
tmp=$(mktemp -d)
out=$(uv run python -m telltale_core.export_schemas "$tmp" 2>&1) || fail schemas "$out"
echo "$(ls "$tmp" | wc -l | tr -d ' ') files"
rm -rf "$tmp"

step "fixtures .........."
out=$(uv run python fixtures/otlp/make_fixtures.py --validate 2>&1) && echo "${out##*$'\n'}" || fail fixtures "$out"

step "collector ........."
if docker info >/dev/null 2>&1; then
  out=$(make -s up 2>&1) || fail collector "$out"
  now=$(python3 -c 'import time; print(time.time_ns())')
  body='{"resourceSpans":[{"resource":{"attributes":[{"key":"service.name","value":{"stringValue":"demo-M00"}}]},"scopeSpans":[{"scope":{"name":"demo"},"spans":[{"traceId":"4bf92f3577b34da6a3ce929d0e0e4736","spanId":"00f067aa0ba902b7","name":"demo-M00","kind":1,"startTimeUnixNano":"'"$now"'","endTimeUnixNano":"'"$now"'"}]}]}]}'
  status=$(curl -s -o /dev/null -w '%{http_code}' -X POST -H 'Content-Type: application/json' \
    --data "$body" http://localhost:4318/v1/traces)
  [ "$status" = "200" ] && echo "up (4318) — test span accepted" || fail collector "HTTP $status"
else
  echo "skipped (Docker not running)"
fi

uv run telltale --version
