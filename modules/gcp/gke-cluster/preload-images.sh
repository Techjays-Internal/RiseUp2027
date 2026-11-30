#!/usr/bin/env bash
# Emulator only (floci-gcp): load locally built images into the k3s node container's containerd.
# Inputs (environment): CLUSTER (cluster name), IMAGES (space-separated image references).
set -euo pipefail
PATH="$PATH:$HOME/.docker/bin:/usr/local/bin:/opt/homebrew/bin"

node=""
for _ in $(seq 1 60); do
  node=$(docker ps --format '{{.Names}}' | grep -E -- "^floci-gcp-gke-.*-${CLUSTER}$" | head -1 || true)
  if [ -n "$node" ] && docker exec "$node" ctr -n k8s.io version >/dev/null 2>&1; then
    break
  fi
  sleep 3
done
if [ -z "$node" ]; then
  echo "k3s node container for cluster ${CLUSTER} not found" >&2
  exit 1
fi

# Docker 29 (containerd image store) keeps multi-platform indexes with only the local platform's
# blobs: save that platform only, and let ctr import it for the node's (same) platform.
platform=$(docker version -f '{{.Server.Os}}/{{.Server.Arch}}')
for img in $IMAGES; do
  docker save --platform "$platform" "$img" | docker exec -i "$node" ctr -n k8s.io images import - >/dev/null
  echo "loaded ${img} into ${node}"
done
