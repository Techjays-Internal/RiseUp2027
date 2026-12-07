# Sourced by every script. Loads config.env and refuses to run against anything but the sandbox.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
export MSYS_NO_PATHCONV=1   # Git Bash on Windows: keep /bos-llm/... SSM names as they are
# Tools installed by winget live outside Git Bash's PATH until a new shell starts.
for d in "$LOCALAPPDATA"/Microsoft/WinGet/Packages/{Hashicorp.Terraform,jqlang.jq}_*; do [ -d "$d" ] && PATH="$d:$PATH"; done
die() { echo "ERROR: $*" >&2; exit 1; }
[ -f config.env ] || die "copy config.env.example to config.env and fill it"
set -a; source config.env; set +a
: "${AWS_PROFILE:?}" "${AWS_ACCOUNT_ID:?}" "${AWS_REGION:?}"
export AWS_PROFILE AWS_REGION AWS_DEFAULT_REGION="$AWS_REGION"
NAME=bos-llm
FORBIDDEN="851725643801 ${FORBIDDEN_ACCOUNT_IDS:-}"   # BOS production is always forbidden
[[ "$AWS_PROFILE" != "default" ]] || die "the default profile is not the sandbox on this machine"
for bad in $FORBIDDEN; do [[ "$AWS_ACCOUNT_ID" != "$bad" ]] || die "$bad is not a sandbox account"; done
actual=$(aws sts get-caller-identity --query Account --output text 2>/dev/null) || die "cannot sign in with profile $AWS_PROFILE (expired SSO? run: aws sso login --profile $AWS_PROFILE)"
[[ "$actual" == "$AWS_ACCOUNT_ID" ]] || die "profile $AWS_PROFILE is account $actual, config.env says $AWS_ACCOUNT_ID"
instance_id() {
  aws ec2 describe-instances --filters "Name=tag:Name,Values=$NAME-host" \
    "Name=instance-state-name,Values=pending,running,stopping,stopped" \
    --query 'Reservations[0].Instances[0].InstanceId' --output text | sed 's/^None$//'
}
