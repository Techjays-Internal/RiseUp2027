# Shared helpers. Sourced, not run.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

die() { echo "error: $*" >&2; exit 1; }

load_config() {
  [[ -f "$ROOT/config.env" ]] || die "config.env missing. Copy config.env.example and fill it in."
  # shellcheck disable=SC1091
  source "$ROOT/config.env"
  : "${PROJECT_ID:?PROJECT_ID not set in config.env}"
  : "${REGION:?REGION not set in config.env}"
  : "${STATE_BUCKET:?STATE_BUCKET not set in config.env}"
  # Hand TF_VAR_* settings to Terraform.
  while IFS= read -r v; do export "${v?}"; done < <(compgen -v TF_VAR_ || true)
}

require_app_env() {
  APP="${1:-}"; ENV="${2:-}"
  [[ -n "$APP" && -n "$ENV" ]] || die "usage: $(basename "$0") <app> <env>"
  [[ -f "$ROOT/apps/$APP/profile.yaml" ]] || die "apps/$APP/profile.yaml not found. Run the infra agent (agent/run.py) first."
  ENV_DIR="$ROOT/envs/$APP/$ENV"
}
