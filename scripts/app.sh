#!/usr/bin/env bash
# app: the BOS application on an environment's host, through its SSM document (modules/app-deploy).
#
#   scripts/app.sh <env> preflight            read-only: is the host ready for BOS? (make app-preflight-<env>)
#   scripts/app.sh <env> deploy               package the four source snapshots (scripts/release.py), YOU approve,
#                                             upload them to the environment's private artifacts bucket, CodeBuild
#                                             builds the four images into the environment's ECR repositories (only
#                                             those missing), then the host pulls them and starts BOS
#                                             (make app-deploy-<env>; also the second half of make up-<env>)
#   scripts/app.sh <env> deploy <release>     redeploy or roll back to a release already uploaded: its images are
#                                             still in ECR, so nothing is rebuilt (make app-deploy-<env> RELEASE=...)
#   scripts/app.sh <env> status               what runs on the host now (read-only; make app-status-<env>)
#
# Needs your sandbox credentials (preflight.sh checks them) and an applied environment. Output is sanitised into
# evidence/deployments/<UTC time>-<env>-app-<action>/, with the release manifest (versions and checksums, no source).
set -euo pipefail

ENV_NAME=${1:?usage: app.sh <env> preflight|deploy|status [release]}
ACTION=${2:?usage: app.sh <env> preflight|deploy|status [release]}
RELEASE=${3:-}
# shellcheck source=envs.sh
. "$(dirname "$0")/envs.sh"
require_env "$ENV_NAME"
case "$ACTION" in preflight | deploy | status) ;; *) echo "action is preflight, deploy or status" >&2; exit 2 ;; esac
[ -z "$RELEASE" ] || [[ "$RELEASE" =~ ^r-[0-9]{8}-[0-9a-f]{8}$ ]] || { echo "a release looks like r-YYYYMMDD-xxxxxxxx" >&2; exit 2; }

REPO=$(cd "$(dirname "$0")/.." && pwd)
ROOT="$REPO/envs/$ENV_NAME"
PYTHON=${PYTHON:-}
if [ -z "$PYTHON" ]; then python3 -c "" >/dev/null 2>&1 && PYTHON=python3 || PYTHON=python; fi
export PYTHONUTF8=1
# shellcheck source=preflight.sh
. "$REPO/scripts/preflight.sh"
preflight "$ENV_NAME"

[ -f "$ROOT/backend.hcl" ] || { echo "no envs/$ENV_NAME/backend.hcl" >&2; exit 1; }
terraform -chdir="$ROOT" init -input=false -reconfigure -backend-config=backend.hcl >/dev/null
INSTANCE=$(terraform -chdir="$ROOT" output -raw instance_id)
DOCUMENT=$(terraform -chdir="$ROOT" output -raw app_document)
OUT="$REPO/evidence/deployments/$(date -u +%Y%m%dT%H%M%SZ)-$ENV_NAME-app-$ACTION"
# Registry environments (D63): images are built on CodeBuild and pulled by the host. Empty for a root without them.
PROJECT=$(terraform -chdir="$ROOT" output -raw image_build_project 2>/dev/null || true)
PREFIX=$(terraform -chdir="$ROOT" output -raw image_repository_prefix 2>/dev/null || true)
IMAGES=$(terraform -chdir="$ROOT" output -json images 2>/dev/null | "$PYTHON" -c "import json,sys; print(' '.join(json.load(sys.stdin)))" 2>/dev/null || true)
LOG_GROUP="/aws/codebuild/$PROJECT"
case "$PROJECT" in "" | *[!a-z0-9-]*) PROJECT="" ;; esac # an output warning, not a project name

wait_for_host() { # a host applied minutes ago (make up-<env>) registers with SSM only after it boots
  local ping waited=0
  while :; do
    ping=$(aws ssm describe-instance-information --filters "Key=InstanceIds,Values=$INSTANCE" \
      --query 'InstanceInformationList[0].PingStatus' --output text 2>/dev/null || echo None)
    [ "$ping" = Online ] && return 0
    [ "$waited" -ge 900 ] && { echo "the host is not reachable through SSM after 15 min (status: $ping)" >&2; return 1; }
    [ "$waited" = 0 ] && echo "waiting for $INSTANCE to come online in SSM (up to 15 min)"
    sleep 15; waited=$((waited + 15))
  done
}

build_images() { # build_images <release>: the release's images in ECR, built by CodeBuild only if missing (D64)
  local release=$1 img missing="" build status=IN_PROGRESS waited=0
  for img in $IMAGES; do
    aws ecr describe-images --repository-name "$PREFIX/$img" --image-ids "imageTag=$release" >/dev/null 2>&1 || missing="$missing $img"
  done
  if [ -n "$missing" ]; then
    echo
    echo "== Build images for $release on CodeBuild ($PROJECT):$missing"
    build=$(aws codebuild start-build --project-name "$PROJECT" \
      --environment-variables-override "name=RELEASE,value=$release,type=PLAINTEXT" --query build.id --output text)
    echo "started build $build; waiting up to 75 min"
    while [ "$waited" -lt 4500 ]; do
      status=$(aws codebuild batch-get-builds --ids "$build" --query 'builds[0].buildStatus' --output text 2>/dev/null || echo IN_PROGRESS)
      [ "$status" = IN_PROGRESS ] || break
      sleep 20; waited=$((waited + 20)); [ $((waited % 300)) = 0 ] && echo "  still building ($((waited / 60)) min)"
    done
    echo "build $status" | tee "$OUT/image-build.txt"
    if [ "$status" != SUCCEEDED ]; then
      echo "not deployed: the image build did not succeed; nothing changed on the host." >&2
      echo "logs: aws logs tail $LOG_GROUP --since 2h" >&2
      return 1
    fi
  else
    echo "images for $release are already in the registry: no build"
  fi
  # Evidence: which image each service runs (repository, tag, digest, scan status), no account ID or registry host.
  for img in $IMAGES; do
    aws ecr describe-images --repository-name "$PREFIX/$img" --image-ids "imageTag=$release" \
      --query 'imageDetails[0].[repositoryName,imageDigest,imageScanStatus.status]' --output text | sed "s/^/  /;s/\t/  $release  /"
  done | tee "$OUT/images.txt"
}

run_document() { # run_document <action> <release> <max wait in s>: send, wait, keep the sanitised output
  local action=$1 release=$2 wait=$3 cmd status=Pending waited=0
  mkdir -p "$OUT"
  cmd=$(aws ssm send-command --instance-ids "$INSTANCE" --document-name "$DOCUMENT" \
    --parameters "action=$action,release=$release" --comment "make app-$ACTION-$ENV_NAME" \
    --query 'Command.CommandId' --output text)
  echo "sent $DOCUMENT action=$action release=$release to $INSTANCE (command $cmd); waiting up to $((wait / 60)) min"
  while [ "$waited" -lt "$wait" ]; do
    status=$(aws ssm get-command-invocation --command-id "$cmd" --instance-id "$INSTANCE" --query Status --output text 2>/dev/null || echo Pending)
    case "$status" in Pending | InProgress | Delayed) sleep 15; waited=$((waited + 15)); [ $((waited % 300)) = 0 ] && echo "  still running ($((waited / 60)) min)" ;; *) break ;; esac
  done
  aws ssm get-command-invocation --command-id "$cmd" --instance-id "$INSTANCE" \
    --query '[StandardOutputContent,StandardErrorContent]' --output text | "$PYTHON" "$REPO/scripts/sanitize.py" | tee "$OUT/output.txt"
  echo "status: $status" | tee -a "$OUT/output.txt"
  echo "evidence: ${OUT#"$REPO"/}/"
  [ "$status" = Success ]
}

case "$ACTION" in
  preflight | status)
    wait_for_host
    run_document "$ACTION" none 600
    ;;
  deploy)
    BUCKET=$(terraform -chdir="$ROOT" output -raw artifacts_bucket)
    if [ -z "$RELEASE" ]; then
      echo
      echo "== Package the release (no AWS)"
      RELEASE=$("$PYTHON" "$REPO/scripts/release.py" | tail -1)
      [[ "$RELEASE" =~ ^r-[0-9]{8}-[0-9a-f]{8}$ ]] || { echo "release.py did not produce a release" >&2; exit 1; }
      DIR="$REPO/.release/$RELEASE"
      echo
      "$PYTHON" -c "import json,sys; m=json.load(open(sys.argv[1])); [print(f'  {r:<16} {v.get(\"branch\",\"?\"):<12} {v.get(\"commit\",\"?\"):<8} {v[\"files\"]:>5} files  sha256 {v[\"sha256\"][:12]}') for r,v in m['repos'].items()]" "$DIR/manifest.json"
      echo
      echo "This uploads internal BOS source to your sandbox's private bucket ($BUCKET), builds its images (CodeBuild,"
      echo "into $ENV_NAME's private ECR repositories) and starts BOS on $ENV_NAME ($INSTANCE): fake model, demo rep only,"
      echo "Gmail reader and worker off, empty send allowlist."
      read -r -p "Type '$ENV_NAME deploy ${RELEASE: -8}' to approve: " answer || answer=""
      [ "$answer" = "$ENV_NAME deploy ${RELEASE: -8}" ] || { echo "not approved: nothing uploaded or run"; exit 1; }
      # A release id is a hash of its content: if every file is already there with the same size, it is the same
      # release (the host checks the SHA-256 sums anyway). Otherwise upload, once more if the CLI dies (D68).
      have=$(aws s3 ls "s3://$BUCKET/releases/$RELEASE/" 2>/dev/null | awk '{print $4 " " $3}' | sort || true)
      want=$(cd "$DIR" && for f in *; do printf '%s %s\n' "$f" "$(wc -c <"$f" | tr -d ' ')"; done | sort)
      if [ -n "$have" ] && [ "$have" = "$want" ]; then
        echo "release $RELEASE is already in s3://$BUCKET/releases/ (same files, same sizes): no upload"
      else
        aws s3 cp --only-show-errors --recursive "$DIR/" "s3://$BUCKET/releases/$RELEASE/" || {
          echo "upload failed (exit $?); retrying once"
          aws s3 cp --only-show-errors --recursive "$DIR/" "s3://$BUCKET/releases/$RELEASE/"
        }
        echo "uploaded s3://$BUCKET/releases/$RELEASE/"
      fi
    else
      read -r -p "Redeploy release $RELEASE on $ENV_NAME ($INSTANCE)? Type '$ENV_NAME deploy ${RELEASE: -8}' to approve: " answer || answer=""
      [ "$answer" = "$ENV_NAME deploy ${RELEASE: -8}" ] || { echo "not approved: nothing run"; exit 1; }
      DIR="$REPO/.release/$RELEASE"
    fi
    mkdir -p "$OUT"
    [ -f "$DIR/manifest.json" ] && cp "$DIR/manifest.json" "$OUT/manifest.json"
    printf 'approved %s app deploy of release %s at %s by %s\n' "$ENV_NAME" "$RELEASE" "$(date -u +%FT%TZ)" "$(whoami)" >"$OUT/approval.txt"
    if [ -n "$PROJECT" ]; then # registry environments: images first, then the host only pulls (D63, D64)
      build_images "$RELEASE"
      WAIT=3600
    else
      WAIT=8100 # the host builds: the document's own limit is 7200 s; wait a little longer
    fi
    wait_for_host
    run_document deploy "$RELEASE" "$WAIT"
    ;;
esac
