#!/usr/bin/env bash
# make demo-M15: submission readiness in one screen (M15).
#   scripts/demo_m15.sh            # quick: README static check, secrets, snapshot size, final report
#   scripts/demo_m15.sh --fresh    # also scripts/readme_check.sh: every README command in a fresh clone
set -uo pipefail
cd "$(dirname "$0")/.."
ok() { [[ $1 -eq 0 ]] && echo "✔" || echo "✘"; }
fail=0

if [[ "${1:-}" == "--fresh" ]]; then
  log="$(mktemp "${TMPDIR:-/tmp}/readme-check.XXXXXX.log")"
  scripts/readme_check.sh >"$log" 2>&1; rc=$?; fail=$((fail + rc))
  echo "fresh clone ............... README commands $(ok $rc)  (log: $log)"
  grep -E '^\[readme-check\] (ok|FAILED)' "$log" | sed 's/^\[readme-check\]/   /'
else
  echo "fresh clone ............... skipped (run with --fresh; results: docs/progress/M15.md)"
fi

uv run --no-project --python 3.12 python scripts/readme_check.py >/dev/null 2>&1; rc=$?; fail=$((fail + rc))
echo "README static check ....... $(ok $rc) (blocks classified, make targets and paths exist)"

gl="$(command -v gitleaks || ls ~/.cache/pre-commit/*/golangenv-default/bin/gitleaks 2>/dev/null | head -1)"
if [[ -n "$gl" ]]; then
  out="$("$gl" detect --source . --log-opts=--all --redact --no-banner 2>&1)"
  commits="$(echo "$out" | grep -oE '[0-9]+ commits scanned' || true)"
  leaks="$(echo "$out" | grep -q 'no leaks found' && echo 0 || echo '>0')"
  [[ "$leaks" == "0" ]] || fail=$((fail + 1))
  echo "gitleaks (full history) ... $leaks findings ($commits)"
else
  echo "gitleaks .................. not installed (brew install gitleaks, or make setup + pre-commit)"
fi

snap="$(git ls-files -co --exclude-from=.gitignore -z \
  | tr '\0' '\n' | grep -vE '(^|/)(\.venv|node_modules|\.git)/|^\.env$' \
  | while IFS= read -r f; do [[ -f "$f" ]] && stat -f '%z' "$f" 2>/dev/null || stat -c '%s' "$f" 2>/dev/null; done \
  | awk '{s+=$1; n++; if ($1>m) m=$1} END {printf "%d files, %.1f MB, largest %.1f MB", n, s/1048576, m/1048576}')"
echo "snapshot (root .gitignore)  $snap (limits: 95 MB/file, 300 MB total)"

uv run python scripts/final_report.py --check >/dev/null 2>&1; rc=$?
total="$(grep -oE 'Modules: \*\*[0-9]+\*\*' docs/progress/FINAL_REPORT.md | grep -oE '[0-9]+')"
donec="$(grep -oE 'DONE: \*\*[0-9]+/[0-9]+\*\*' docs/progress/FINAL_REPORT.md | grep -oE '[0-9]+/[0-9]+')"
echo "final report .............. docs/progress/FINAL_REPORT.md ($total modules, DONE $donec) $( [[ $rc -eq 0 ]] && echo 'current' || echo 'STALE: regenerate')"
echo "bootcamp-submit check ..... run by the user (DECISIONS.md \"M15 briefing answers\" Q2)"
echo "tag ....................... v0.1.0 prepared for the orchestrator (docs/RELEASE_NOTES.md)"
exit $(( fail > 0 ? 1 : 0 ))
