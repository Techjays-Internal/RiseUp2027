#!/bin/bash
# Runs on a BOS host (through SSM): container health and BOS's own preflight, read-only.
cd /opt/salesops-v15/bos-v1.5 || { echo "BOS is not deployed on this host: run make bos-<env>-release"; exit 1; }
export HOME=/root
docker compose ps --format 'table {{.Service}}\t{{.Status}}'
echo
scripts/preflight.sh --skip-email 2>&1 | sed 's/\x1b\[[0-9;]*m//g' | tail -14
