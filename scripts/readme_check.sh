#!/usr/bin/env bash
# M15-T01: run every README command in a fresh clone.
#
#   scripts/readme_check.sh                 # fresh clone of this checkout's HEAD, run blocks
#   scripts/readme_check.sh --full          # also the slow blocks (make evals, make evals-doc)
#   scripts/readme_check.sh --static        # static checks only, in place (no clone)
#   READMECHECK_SRC=git@github.com:Hethshah/telltale.git READMECHECK_REF=main scripts/readme_check.sh
#
# Only committed changes are checked (it clones). The clone is kept under $READMECHECK_DIR
# (default: a new temp dir) so failures can be inspected.
set -euo pipefail
here="$(cd "$(dirname "$0")/.." && pwd)"
py() { uv run --no-project --python 3.12 python "$@"; }

if [[ "${1:-}" == "--static" ]]; then
  shift
  exec uv run --no-project --python 3.12 python "$here/scripts/readme_check.py" --root "$here" "$@"
fi

src="${READMECHECK_SRC:-$here}"
ref="${READMECHECK_REF:-$(git -C "$here" rev-parse HEAD)}"
dir="${READMECHECK_DIR:-$(mktemp -d "${TMPDIR:-/tmp}/telltale-readme-check.XXXXXX")}"
echo "[readme-check] fresh clone of $src @ $ref → $dir/telltale"
git clone --quiet --no-local "$src" "$dir/telltale"
git -C "$dir/telltale" checkout --quiet "$ref"
cd "$dir/telltale"
unset VIRTUAL_ENV
py scripts/readme_check.py --root "$dir/telltale" --run "$@"
