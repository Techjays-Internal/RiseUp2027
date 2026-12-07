#!/usr/bin/env bash
# Runs ON the host. Stops the stack; volumes (keys, spend history, metrics) are kept.
set -euo pipefail
cd "$(dirname "$0")"
docker compose down
