#!/usr/bin/env bash
# Open Mission Control of a local-mode BOS host on your laptop, through SSM (no SSH, no
# open port): http://localhost:5544/mc/ while this runs. Ctrl-C closes the tunnel.
#
#   scripts/aws/tunnel.sh <env> [local-port]
# Needs the Session Manager plugin: brew install --cask session-manager-plugin
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
ENV="${1:?usage: tunnel.sh <env> [local-port]}"; PORT="${2:-5544}"
# shellcheck disable=SC1091
source "$ROOT/config.aws.env"
export AWS_PROFILE AWS_REGION
[[ "$AWS_PROFILE" != "default" ]] || { echo "refusing the default profile"; exit 1; }
command -v session-manager-plugin >/dev/null || { echo "install it: brew install --cask session-manager-plugin"; exit 1; }
iid=$(cd "$ROOT/envs/bos/$ENV" && terraform output -raw instance_id)
echo "Mission Control for bos-$ENV: http://localhost:$PORT/mc/   (Ctrl-C to close)"
aws ssm start-session --target "$iid" --document-name AWS-StartPortForwardingSession \
  --parameters "portNumber=5544,localPortNumber=$PORT"
