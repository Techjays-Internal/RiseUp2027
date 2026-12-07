#!/usr/bin/env bash
# Score every sample deal against its labels and print one summary line per deal.
# Usage: eval/run_all.sh [--engine offline|claude|auto]
set -euo pipefail
cd "$(dirname "$0")/.."
ENGINE="${2:-offline}"
[[ "${1:-}" == "--engine" ]] && ENGINE="${2:-offline}"

for labels in eval/labels_*.json; do
  name=$(basename "$labels" .json | sed 's/^labels_//')
  echo "===== $name"
  python3 -m gapfinder.evaluate "samples/$name" "$labels" --engine "$ENGINE"
  echo
done
