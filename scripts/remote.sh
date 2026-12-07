#!/usr/bin/env bash
# Run a command on the GPU host through SSM (no SSH, no open port), with the current code:
#   scripts/remote.sh "<command>" [timeout-seconds]
# Uploads the code bundle to S3, the host syncs it to /opt/w2/code and runs the command there, the
# host's results/ go back to S3, and this script pulls them into results/. The full log of the run is
# saved under evidence/remote/.
source "$(dirname "$0")/lib.sh"
CMD=${1:?command}; TIMEOUT=${2:-3600}
: "${ARTIFACT_BUCKET:?run bootstrap first}"
IID=$(instance_id); [ -n "$IID" ] || die "no GPU host; run make up"
state=$(aws ec2 describe-instances --instance-ids "$IID" --query 'Reservations[0].Instances[0].State.Name' --output text)
[ "$state" = running ] || die "host $IID is $state; run make start"

aws s3 sync . "s3://$ARTIFACT_BUCKET/w2/code/" --delete --only-show-errors \
  --exclude ".git/*" --exclude "*.terraform*" --exclude "*.tfstate*" --exclude "*.tfplan" --exclude "infra/*" \
  --exclude "evidence/*" --exclude "results/*" --exclude ".env" --exclude "config.env" --exclude "*__pycache__*"

HOST_SCRIPT=$(cat <<EOS
set -uo pipefail
export HOME=/root
source /opt/w2/host.env
aws s3 sync s3://\$ARTIFACT_BUCKET/w2/code/ /opt/w2/code/ --delete --exclude 'results/*' --only-show-errors
cd /opt/w2/code && chmod +x serving/*.sh pipeline/*.sh
bash -c $(printf %q "$CMD"); rc=\$?
aws s3 sync /opt/w2/code/results s3://\$ARTIFACT_BUCKET/w2/results/ --only-show-errors
exit \$rc
EOS
)
params=$(jq -n --arg c "$HOST_SCRIPT" --arg t "$TIMEOUT" '{commands:[$c], executionTimeout:[$t]}')
cid=$(aws ssm send-command --instance-ids "$IID" --document-name AWS-RunShellScript \
  --comment "w2: ${CMD:0:90}" --parameters "$params" \
  --output-s3-bucket-name "$ARTIFACT_BUCKET" --output-s3-key-prefix "w2/ssm-logs" \
  --query Command.CommandId --output text)
echo "command $cid on $IID: $CMD"
while :; do
  sleep 15
  st=$(aws ssm get-command-invocation --command-id "$cid" --instance-id "$IID" --query Status --output text 2>/dev/null || echo Pending)
  case "$st" in Pending|InProgress|Delayed) printf '.';; *) echo; break;; esac
done
mkdir -p evidence/remote
log="evidence/remote/$(date -u +%Y%m%dT%H%M%SZ)-$cid.log"
{ echo "# $CMD"; echo "# status $st, instance $IID"
  aws s3 cp "s3://$ARTIFACT_BUCKET/w2/ssm-logs/$cid/$IID/awsrunShellScript/0.awsrunShellScript/stdout" - 2>/dev/null
  echo "# --- stderr"
  aws s3 cp "s3://$ARTIFACT_BUCKET/w2/ssm-logs/$cid/$IID/awsrunShellScript/0.awsrunShellScript/stderr" - 2>/dev/null
} > "$log" || true
tail -n 40 "$log"
aws s3 sync "s3://$ARTIFACT_BUCKET/w2/results/" results/ --only-show-errors
echo "log: $log   status: $st"
[ "$st" = Success ]
