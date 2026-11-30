#!/usr/bin/env bash
# Run a local script on an environment's host through SSM (no SSH), print its output.
#   scripts/aws/run-on-host.sh <app> <env> <script> [args...]
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
APP="${1:?app}"; ENV="${2:?env}"; SCRIPT="${3:?script}"; shift 3
# shellcheck disable=SC1091
source "$ROOT/config.aws.env"
export AWS_PROFILE AWS_REGION
[[ "$AWS_PROFILE" != "default" ]] || { echo "refusing the default profile"; exit 1; }
[[ "$(aws sts get-caller-identity --query Account --output text)" == "$AWS_ACCOUNT_ID" ]] || { echo "wrong account"; exit 1; }

iid=$(cd "$ROOT/envs/$APP/$ENV" && terraform output -raw instance_id)
# A host that was just created takes a minute or two to register with SSM.
for _ in $(seq 1 60); do
  [[ "$(aws ssm describe-instance-information --filters "Key=InstanceIds,Values=$iid" \
        --query 'InstanceInformationList[0].PingStatus' --output text 2>/dev/null)" == "Online" ]] && break
  sleep 10
done
# The script travels base64-encoded inside the command, so quoting can't break it.
b64=$(base64 < "$SCRIPT" | tr -d '\n')
params=$(jq -n --arg c "echo $b64 | base64 -d > /tmp/run.sh && bash /tmp/run.sh $*" '{commands: [$c]}')
cid=$(aws ssm send-command --instance-ids "$iid" --document-name AWS-RunShellScript \
        --comment "riseup: $(basename "$SCRIPT")" --timeout-seconds 3600 \
        --parameters "$params" --query Command.CommandId --output text)
for _ in $(seq 1 370); do
  st=$(aws ssm get-command-invocation --command-id "$cid" --instance-id "$iid" --query Status --output text 2>/dev/null || echo Pending)
  [[ "$st" =~ ^(Success|Failed|TimedOut|Cancelled)$ ]] && break
  sleep 10
done
aws ssm get-command-invocation --command-id "$cid" --instance-id "$iid" --query StandardOutputContent --output text
err=$(aws ssm get-command-invocation --command-id "$cid" --instance-id "$iid" --query StandardErrorContent --output text)
[[ -n "$err" && "$err" != "None" ]] && echo "--- stderr:" && echo "$err" | tail -20
echo "--- $st"
[[ "$st" == "Success" ]]
