#!/usr/bin/env bash
# Port-forward one service from the host to this laptop over SSM (needs the Session Manager plugin):
#   scripts/tunnel.sh 3000   Grafana    http://localhost:3000  (user admin, password: make grafana-password)
#   scripts/tunnel.sh 4000   gateway    http://localhost:4000
#   scripts/tunnel.sh 9090   Prometheus http://localhost:9090
source "$(dirname "$0")/lib.sh"
PORT=${1:-3000}; IID=$(instance_id); [ -n "$IID" ] || die "no GPU host"
aws ssm start-session --target "$IID" --document-name AWS-StartPortForwardingSession \
  --parameters "{\"portNumber\":[\"$PORT\"],\"localPortNumber\":[\"$PORT\"]}"
