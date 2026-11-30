#!/bin/bash
# Runs on a BOS host: status of every container, and the last log lines of the named services.
#   bos-logs.sh [service ...]
cd /opt/salesops-v15/bos-v1.5 || exit 1
docker compose ps -a --format 'table {{.Service}}\t{{.Status}}'
for s in "$@"; do echo "===== $s"; docker compose logs --no-color --tail 40 "$s" 2>&1 | cut -c1-300; done
