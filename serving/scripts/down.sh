#!/usr/bin/env bash
# Teardown. Pass --purge to also delete volumes (downloaded model weights,
# Prometheus/Grafana data) so the next ./up.sh starts completely from scratch.
set -euo pipefail
cd "$(dirname "$0")/.."   # -> serving/

if [ "${1:-}" = "--purge" ]; then
  echo "==> Stopping stack and deleting volumes"
  docker-compose down -v
else
  echo "==> Stopping stack (volumes kept; use --purge to also wipe them)"
  docker-compose down
fi

echo "Done. If you're not using Docker/Colima again right now, also run: colima stop"
