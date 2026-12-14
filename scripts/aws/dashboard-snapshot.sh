#!/usr/bin/env bash
# Save the model dashboard's graphs as PNGs (CloudWatch renders them: GetMetricWidgetImage),
# so the evidence is in the repo, not behind a console link.
#   scripts/aws/dashboard-snapshot.sh [hours-back]     -> llmops/results/dashboard/*.png
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
HOURS="${1:-3}"
# shellcheck disable=SC1091
source "$ROOT/config.aws.env"
export AWS_PROFILE AWS_REGION
[[ "$AWS_PROFILE" != "default" ]] || { echo "refusing the default profile"; exit 1; }
[[ "$(aws sts get-caller-identity --query Account --output text)" == "$AWS_ACCOUNT_ID" ]] || { echo "wrong account"; exit 1; }
out="$ROOT/llmops/results/dashboard"
mkdir -p "$out"
body=$(aws cloudwatch get-dashboard --dashboard-name bos-staging-model --query DashboardBody --output text)
BODY="$body" python3 - "$HOURS" <<'PY' >"$out/.widgets"
import json, os, re, sys
hours = int(sys.argv[1])
for w in json.loads(os.environ["BODY"])["widgets"]:
    if w["type"] != "metric":
        continue
    p = dict(w["properties"], start=f"-PT{hours}H", end="P0D", width=900, height=400)
    name = re.sub(r"[^a-z0-9]+", "-", p["title"].lower()).strip("-")
    print(name + "\t" + json.dumps(p))
PY
while IFS=$'\t' read -r name widget; do
  aws cloudwatch get-metric-widget-image --metric-widget "$widget" --output text --query MetricWidgetImage \
    | base64 -d > "$out/$name.png"
  echo "  $name.png"
done < "$out/.widgets"
rm -f "$out/.widgets"
echo "saved to llmops/results/dashboard/ (last $HOURS hours)"
