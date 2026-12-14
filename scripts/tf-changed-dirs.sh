#!/usr/bin/env bash
# Print the Terraform directories that a change touches, for CI to validate and scan only those:
#   - every root or module directory holding a changed file (a change under <module>/tests/ counts
#     for <module>), and
#   - every root or module that sources a changed module through a local path ("../../modules/...")
#     directly or through other local modules (repeated until nothing new is added).
# One directory per line, repository-relative, sorted. Pass the list to scripts/ci-validate.sh and
# scripts/ci-policy.sh as arguments or in CI_TF_DIRS.
#
# Changes to shared inputs (policies/, the CI scripts, the risk register, .terraform-version) affect every
# root, so then every Terraform directory is printed. Empty output: no Terraform directory is affected.
#
# Usage: scripts/tf-changed-dirs.sh [BASE_REF]   (default origin/main)
# Compares the merge base of BASE_REF and HEAD with the working tree, so it covers a pull request in CI
# and uncommitted local changes alike.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
BASE="${1:-origin/main}"

if ! mb="$(git merge-base "$BASE" HEAD 2>/dev/null)"; then
  echo "tf-changed-dirs: cannot find a merge base with '$BASE' (fetch it first, e.g. git fetch origin main)" >&2
  exit 2
fi

# Every Terraform directory, as scripts/ci-validate.sh finds them.
all_dirs() {
  { find modules -name '*.tf' -not -path '*/.terraform/*' -not -path '*/tests/*' -exec dirname {} \; ;
    for d in deployments/*/terraform examples/* llmops/infra skills/terraform-modules/examples/*; do ls "$d"/*.tf >/dev/null 2>&1 && echo "$d"; done; } | sort -u
}

# normalise a/b/../c -> a/c without touching the file system (the target may have been deleted).
normalise() {
  local rest="$1/" part out=""
  while [ -n "$rest" ]; do
    part="${rest%%/*}"; rest="${rest#*/}"
    case "$part" in
      ''|.) ;;
      ..) case "$out" in */*) out="${out%/*}" ;; *) out="" ;; esac ;;
      *) out="${out:+$out/}$part" ;;
    esac
  done
  echo "$out"
}

changed_files="$({ git diff --name-only "$mb"; git ls-files --others --exclude-standard; } | sort -u)"
[ -n "$changed_files" ] || exit 0

if grep -qE '^(policies/|scripts/(ci-validate|ci-policy|risk-skips|tf-changed-dirs)\.(sh|py)$|infra-pilot(\.aws)?\.yaml$|\.terraform-version$|\.tflint)' <<<"$changed_files"; then
  all_dirs
  exit 0
fi

known="$(all_dirs)"
selected=""   # newline-separated (bash 3.2 on macOS has no associative arrays)
is_selected() { grep -qxF "$1" <<<"$selected"; }
select_dir() { selected="${selected:+$selected
}$1"; }

# A changed file belongs to the deepest known Terraform directory that contains it.
while IFS= read -r f; do
  case "$f" in modules/*|deployments/*/terraform/*|examples/*|llmops/infra/*|skills/terraform-modules/examples/*) ;; *) continue ;; esac
  d="$(dirname "$f")"
  while [ "$d" != "." ]; do
    if grep -qxF "$d" <<<"$known"; then is_selected "$d" || select_dir "$d"; break; fi
    d="$(dirname "$d")"
  done
done <<<"$changed_files"

# Local module sources of each directory, resolved to repository paths: "dir<TAB>module".
edges="$(while IFS= read -r d; do
  { grep -hoE '^[[:space:]]*source[[:space:]]*=[[:space:]]*"\.\.?/[^"]+"' "$d"/*.tf 2>/dev/null || true; } |
    sed -E 's/.*"([^"]+)"/\1/' | while IFS= read -r src; do
      printf '%s\t%s\n' "$d" "$(normalise "$d/$src")"
    done
done <<<"$known")"

# Add dependents until nothing changes.
added=1
while [ "$added" -eq 1 ]; do
  added=0
  while IFS=$'\t' read -r d m; do
    [ -n "$d" ] || continue
    if is_selected "$m" && ! is_selected "$d"; then select_dir "$d"; added=1; fi
  done <<<"$edges"
done

[ -n "$selected" ] || exit 0
sort -u <<<"$selected"
