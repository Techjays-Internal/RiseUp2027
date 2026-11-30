#!/usr/bin/env bash
# instance: stop or start an environment's host between sessions (make stop-<env> / start-<env>).
# A stopped host costs only its disks and public IP; the data volume and the Elastic IP (and so the hostname) stay.
set -euo pipefail

ENV_NAME=${1:?usage: instance.sh <env> stop|start}
ACTION=${2:?usage: instance.sh <env> stop|start}
case "$ACTION" in stop | start) ;; *) echo "action is stop or start" >&2; exit 2 ;; esac
# shellcheck source=envs.sh
. "$(dirname "$0")/envs.sh"
require_env "$ENV_NAME"
REPO=$(cd "$(dirname "$0")/.." && pwd)
ROOT="$REPO/envs/$ENV_NAME"
# shellcheck source=preflight.sh
. "$REPO/scripts/preflight.sh"
preflight "$ENV_NAME"

terraform -chdir="$ROOT" init -input=false -reconfigure -backend-config=backend.hcl >/dev/null
ID=$(terraform -chdir="$ROOT" output -raw instance_id)
if [ "$ACTION" = stop ]; then
  aws ec2 stop-instances --instance-ids "$ID" --query 'StoppingInstances[0].CurrentState.Name' --output text
else
  aws ec2 start-instances --instance-ids "$ID" --query 'StartingInstances[0].CurrentState.Name' --output text
fi
