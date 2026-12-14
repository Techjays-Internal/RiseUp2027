#!/usr/bin/env bash
# Create envs/<app>/<env> from the template. Safe to re-run: it refuses to overwrite.
source "$(dirname "$0")/lib.sh"
require_app_env "$@"
load_config

[[ -e "$ENV_DIR" ]] && die "$ENV_DIR already exists"
mkdir -p "$ENV_DIR"
cp "$ROOT"/envs/_template/*.tf "$ENV_DIR/"
cat > "$ENV_DIR/terraform.tfvars" <<TFVARS
project_id = "$PROJECT_ID"
region     = "$REGION"
app        = "$APP"
env        = "$ENV"
TFVARS
echo "created envs/$APP/$ENV"
