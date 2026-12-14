#!/usr/bin/env bash
# Build the app image with Cloud Build and roll it out. Terraform ignores the image,
# so releases never show up as infrastructure drift.
source "$(dirname "$0")/lib.sh"
require_app_env "${1:-}" "${2:-}"
load_config
SRC="${3:?usage: release.sh <app> <env> <path-to-app-repo>}"
[[ -f "$SRC/Dockerfile" ]] || die "$SRC has no Dockerfile"

tag=$(git -C "$SRC" rev-parse --short HEAD 2>/dev/null || date +%Y%m%d%H%M%S)
image="$REGION-docker.pkg.dev/$PROJECT_ID/$APP-$ENV/$APP:$tag"

gcloud builds submit "$SRC" --project "$PROJECT_ID" --region "$REGION" --tag "$image"
gcloud run deploy "$APP-$ENV" --project "$PROJECT_ID" --region "$REGION" --image "$image"
